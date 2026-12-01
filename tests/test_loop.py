"""Loop tests that use a fake model and a fake board."""

import dataclasses
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness import config, loop, runner, wrapper
from harness.llm import ModelError, Reply
from harness.runner import LedReading, OutputLine, RunResult
from tasks import TASKS

PROJECT = Path(__file__).resolve().parent.parent
TASK = TASKS[1]
CODE = "print('hello')"
REPLY = f"```python\n{CODE}\n```"


def board_run(status=runner.OK, gap=1.0, error="", recovery=runner.SOFT_RESET):
    lines = [OutputLine(i * gap, "hello") for i in range(5)]
    return RunResult(status, lines, error=error, recovery=recovery)


GOOD = board_run()
TOO_FAST = board_run(gap=0)


def traceback(error):
    return f'Traceback (most recent call last):\n  File "<string>", line 1, in <module>\n{error}'


class FakeModel:
    """Gives prepared replies and saves every conversation it was sent."""
    name, seed, context_size = "fake-model", 42, 32768

    def __init__(self, *replies):
        self.replies = list(replies)
        self.conversations = []

    def ask(self, messages):
        self.conversations.append([dict(message) for message in messages])
        reply = self.replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return Reply(reply, "stop", 10, 20)


class LoopTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.runs_dir = Path(folder.name) / "runs"

    def solve(self, replies, runs=(), task=TASK):
        self.model = FakeModel(*replies)
        self.shown = []
        with patch.object(runner, "run_code", side_effect=list(runs)) as self.board:
            return loop.solve(task, self.model, self.runs_dir, show=self.shown.append)

    def read(self, result, name):
        return (Path(result.folder) / name).read_text()

    def read_json(self, result, name):
        return json.loads(self.read(result, name))

    # --- The loop ---

    def test_passes_on_the_first_attempt(self):
        result = self.solve([REPLY], [GOOD])
        self.assertEqual((result.result, result.outcomes), (loop.PASSED, [loop.PASS]))
        program, _ = wrapper.wrap(CODE + "\n", watch_led=False)
        self.board.assert_called_once_with(program, TASK.timeout)

    def test_repairs_its_code_after_feedback(self):
        result = self.solve([REPLY, REPLY], [TOO_FAST, GOOD])
        self.assertEqual(result.result, loop.PASSED)
        self.assertEqual(result.outcomes, [loop.WRONG_BEHAVIOR, loop.PASS])

        second = self.model.conversations[1]
        self.assertEqual([m["role"] for m in second], ["system", "user", "assistant", "user"])
        self.assertEqual(second[2]["content"], REPLY)
        self.assertIn("FAIL: expected about 1 second", second[3]["content"])

    def test_stops_after_the_last_attempt(self):
        count = config.MAX_ATTEMPTS
        result = self.solve([REPLY] * (count + 1), [TOO_FAST] * (count + 1))
        self.assertEqual(result.result, loop.FAILED)
        self.assertEqual(result.outcomes, [loop.WRONG_BEHAVIOR] * count)
        self.assertEqual(self.board.call_count, count)

    def test_rejected_replies_count_but_never_reach_the_board(self):
        result = self.solve([
            "no code here",
            "```python\nprint('hi'\n```",
            "```python\nimport os\n```",
            REPLY,
        ], [GOOD])
        self.assertEqual(result.outcomes, [loop.FORMAT, loop.SYNTAX, loop.BLOCKED, loop.PASS])
        self.assertEqual(self.board.call_count, 1)

    def test_the_first_message_has_only_the_task_pin_map_and_format(self):
        self.solve([REPLY], [GOOD])
        self.assertEqual(self.model.conversations[0], [
            {"role": "system", "content": loop.SYSTEM_PROMPT},
            {"role": "user", "content": TASK.prompt},
        ])

    # --- Board results ---

    def test_board_errors_are_sorted_by_type(self):
        cases = {
            "SyntaxError: invalid syntax": loop.SYNTAX,
            "NameError: name 'time' isn't defined": loop.WRONG_API,
            "AttributeError: 'module' object has no attribute 'x'": loop.WRONG_API,
            "ImportError: no module named 'x'": loop.WRONG_API,
            "TypeError: function takes 1 positional arguments": loop.WRONG_API,
            "ZeroDivisionError: divide by zero": loop.WRONG_BEHAVIOR,
            "ValueError: TypeError: confusing text": loop.WRONG_BEHAVIOR,
        }
        for error, outcome in cases.items():
            with self.subTest(error):
                run = board_run(runner.ERROR, error=traceback(error))
                result = self.solve([REPLY, REPLY], [run, GOOD])
                self.assertEqual(result.outcomes[0], outcome)
                self.assertIn(traceback(error), self.model.conversations[1][3]["content"])

    def test_a_timeout_fails_even_if_the_output_was_right(self):
        result = self.solve([REPLY, REPLY], [board_run(runner.TIMEOUT), GOOD])
        self.assertEqual(result.outcomes, [loop.TIMEOUT, loop.PASS])
        self.assertTrue(self.model.conversations[1][3]["content"].startswith(
            "TIMEOUT: the program was still running after 10 s.\n"
            f"The task is: {TASK.prompt}\nLast output:\nhello\n"))

    def test_long_timeout_feedback_still_repeats_the_task(self):
        for task in TASKS.values():
            run = RunResult(runner.TIMEOUT, [OutputLine(0, "x" * 5000)])
            _, feedback = loop.judge(task, None, run)
            self.assertIn(f"The task is: {task.prompt}\n", loop.shorten(feedback))

    def test_long_feedback_is_shortened(self):
        run = board_run(runner.ERROR, error=traceback("ValueError: " + "x" * 9000 + "END"))
        self.solve([REPLY, REPLY], [run, GOOD])
        feedback = self.model.conversations[1][3]["content"]
        self.assertLess(len(feedback), 1200)
        self.assertIn("Traceback", feedback)
        self.assertIn("END", feedback)

    # --- Problems that are not the model's fault ---

    def test_a_usb_problem_is_not_counted(self):
        usb = board_run(runner.HARNESS_ERROR, error="USB unplugged", recovery=runner.FAILED)
        result = self.solve([REPLY, REPLY], [TOO_FAST, usb])
        self.assertEqual(result.result, loop.HARNESS_ERROR)
        self.assertEqual(result.outcomes, [loop.WRONG_BEHAVIOR])
        self.assertEqual(result.error, "USB unplugged")

    def test_a_server_problem_is_not_counted(self):
        result = self.solve([ModelError("server stopped")])
        self.assertEqual((result.result, result.outcomes), (loop.HARNESS_ERROR, []))
        self.assertEqual(self.read_json(result, "run.json")["error"], "server stopped")

    def test_a_stuck_board_stops_the_loop(self):
        stuck = board_run(gap=0, recovery=runner.FAILED)
        result = self.solve([REPLY, REPLY], [stuck, GOOD])
        self.assertEqual((result.result, result.outcomes),
                         (loop.HARNESS_ERROR, [loop.WRONG_BEHAVIOR]))

    def test_a_pass_still_counts_if_the_board_then_gets_stuck(self):
        result = self.solve([REPLY], [board_run(recovery=runner.FAILED)])
        self.assertEqual(result.result, loop.PASSED)
        self.assertIn("Press EN", result.error)

    # --- The pin spy ---

    def test_led_readings_reach_the_checker_and_the_log(self):
        seen = []
        task = dataclasses.replace(TASK, watch_led=True,
                                   check=lambda run: seen.append(run.led) or TASK.check(run))
        run = board_run()
        run.lines = [OutputLine(0, "tag PIN:0 0"), OutputLine(0, "tag PIN:1 50"),
                     *run.lines, OutputLine(5, "tag END 2")]
        with patch.object(wrapper, "wrap", return_value=("program", "tag")) as wrap:
            result = self.solve([REPLY], [run], task)

        wrap.assert_called_once_with(CODE + "\n", True, False)
        self.assertEqual(result.result, loop.PASSED)
        self.assertEqual(seen, [[LedReading(0, 0), LedReading(50, 1)]])
        self.assertEqual(self.read(result, "attempt_1/led.csv"), "ms,led\n0,0\n50,1\n")
        self.assertTrue(any(text.endswith("\n.#") for text in self.shown))
        self.assertNotIn("led", self.read_json(result, "attempt_1/result.json")["run"])

    def test_timeout_feedback_says_what_the_led_did(self):
        task = dataclasses.replace(TASK, watch_led=True)
        run = RunResult(runner.TIMEOUT, [OutputLine(0, "tag PIN:0 0"), OutputLine(0, "tag PIN:0 50")],
                        duration=0.3, recovery=runner.SOFT_RESET)
        with patch.object(wrapper, "wrap", return_value=("program", "tag")):
            self.solve([REPLY] * 5, [run] + [board_run(runner.TIMEOUT)] * 4, task)
        self.assertIn("Last output:\n(none)\n\nLED before the timeout: no blinks "
                      "(it never turned on).", self.model.conversations[1][3]["content"])
        self.assertNotIn("LED before", self.model.conversations[2][5]["content"])  # no readings

    def test_missing_led_readings_are_not_counted_and_cannot_pass(self):
        task = dataclasses.replace(TASK, watch_led=True)
        result = self.solve([REPLY], [board_run()], task)  # correct output, but no readings
        self.assertEqual((result.result, result.outcomes), (loop.HARNESS_ERROR, []))
        self.assertIn("pin spy didn't finish", result.error)

    # --- The run log ---

    def test_saves_the_evidence_for_every_attempt(self):
        result = self.solve(["no code here", REPLY], [GOOD])
        info = self.read_json(result, "run.json")
        self.assertEqual((info["result"], info["attempts"], info["model"], info["seed"],
                          info["context_size"]), ("passed", 2, "fake-model", 42, 32768))

        self.assertEqual(self.read(result, "attempt_1/reply.txt"), "no code here")
        self.assertFalse((Path(result.folder) / "attempt_1/code.py").exists())
        self.assertEqual(self.read_json(result, "attempt_1/result.json")["outcome"], "format")

        for number in (1, 2):
            self.assertEqual(self.read_json(result, f"attempt_{number}/prompt.json"),
                             self.model.conversations[number - 1])
        self.assertEqual(self.read(result, "attempt_2/code.py"), CODE + "\n")
        self.assertIn("[  1.00 s] hello", self.read(result, "attempt_2/output.txt"))
        saved = self.read_json(result, "attempt_2/result.json")
        self.assertEqual((saved["outcome"], saved["run"]["recovery"]), ("pass", "soft_reset"))

    def test_never_overwrites_an_earlier_run(self):
        folders = {self.solve([REPLY], [GOOD]).folder for _ in range(3)}
        self.assertEqual(len(folders), 3)

    def test_ctrl_c_is_logged_as_interrupted(self):
        with self.assertRaises(KeyboardInterrupt):
            self.solve([KeyboardInterrupt()])
        saved = json.loads(next(self.runs_dir.glob("*/run.json")).read_text())
        self.assertEqual(saved["result"], "interrupted")

    # --- The safety rule ---

    def test_only_the_loop_gives_code_to_the_runner(self):
        files = [PROJECT / "run_task.py", PROJECT / "mcp_server.py", *PROJECT.glob("harness/*.py"), *PROJECT.glob("tasks/*.py")]
        users = {f.name: f.read_text().count("run_code(") for f in files if f.name != "runner.py"}
        self.assertEqual({name: n for name, n in users.items() if n}, {"loop.py": 1, "status.py": 1})
        # The status display only sends our own program, never the model's code.
        status = (PROJECT / "board" / "status_display.py").read_text()
        self.assertEqual(status.count("exec("), 1)
        self.assertIn('exec(compile(driver, "ssd1306.py", "exec"), names)', status)


if __name__ == "__main__":
    unittest.main()
