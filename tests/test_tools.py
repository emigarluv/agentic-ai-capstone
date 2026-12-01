"""Board tool tests that use a fake board. These don't need the mcp package."""

import json
from unittest.mock import patch

from harness import config, loop, runfile, runner, tools
from harness.runner import LedReading, OutputLine, RunResult
from tasks import TASKS
from tests.run_helpers import RunTest
from tests.test_runfile import start_program

CODE = "print('hello')"
BLOCKED_CODE = "import os"


def board_run(status=runner.OK, gap=1.0, texts=("hello",) * 5, error="",
              recovery=runner.SOFT_RESET):
    lines = [OutputLine(i * gap, text) for i, text in enumerate(texts)]
    return RunResult(status, lines, error=error, recovery=recovery)


class ToolsTest(RunTest):
    def setUp(self):
        super().setUp()
        for name in ("run_code", "recover_board"):
            change = patch.object(runner, name)
            setattr(self, name, change.start())
            self.addCleanup(change.stop)
        self.board = self.run_code
        self.board.side_effect = lambda program, seconds: board_run()
        self.start(TASKS[1])

    def use(self, tool, **arguments):
        """Save a request, then use the tool the way Langflow does."""
        self.request_id = self.save(tool, **arguments)
        return self.send(tool, **arguments)

    def send(self, tool, **arguments):
        return getattr(tools, tool)(self.request_id, **arguments)

    def run_on_board(self, code=CODE, seconds=5):
        return self.use("run_on_board", code=code, seconds=seconds)

    def submit(self, code=CODE):
        return self.use("submit", code=code)

    def left(self, result):
        return (result["tool_requests_left"], result["board_runs_left"],
                result["submissions_left"], result["run_over"])

    def read(self, name, number=1):
        return (self.run_file.folder / f"request_{number:02d}" / name).read_text()


class RunOnBoardTest(ToolsTest):
    def test_says_what_happened_without_grading(self):
        self.board.side_effect = [board_run(texts=["a", "b"]), board_run(texts=[])]
        with patch.object(tools, "judge") as judge:
            first, second = self.run_on_board(), self.run_on_board()
        judge.assert_not_called()
        self.assertEqual((first["outcome"], first["message"]), (tools.FINISHED, "Output:\na\nb"))
        self.assertEqual(second["message"], "Output:\n(none)")
        self.assertEqual(self.left(second), (13, 8, 5, False))
        self.assertEqual(self.board.call_args.args[1], 5)

    def test_reports_errors_and_timeouts(self):
        self.board.side_effect = [
            board_run(runner.ERROR, texts=["Traceback", "NameError: x"], error="NameError: x"),
            board_run(runner.TIMEOUT, texts=["still going"]),
        ]
        result = self.run_on_board()
        self.assertEqual((result["outcome"], result["message"]),
                         (tools.ERROR, "Output:\nTraceback\nNameError: x"))
        result = self.run_on_board(seconds=2.5)
        self.assertEqual((result["outcome"], result["message"]), (
            loop.TIMEOUT,
            "TIMEOUT: the program was still running after 2.5 s.\nOutput:\nstill going"))

    def test_checks_the_time_limit(self):
        for number, seconds in enumerate((0, 0.5, -1, 15.1, 10**30), start=1):
            with self.subTest(seconds=seconds):
                result = self.run_on_board(seconds=seconds)
                self.assertEqual(result["outcome"], tools.INVALID)
                self.assertEqual(self.left(result), (15 - number, 10, 5, False))
        self.board.assert_not_called()
        for seconds in (1, 15):
            self.assertEqual(self.run_on_board(seconds=seconds)["outcome"], tools.FINISHED)

    def test_long_output_is_shortened(self):
        self.board.side_effect = [board_run(texts=["x" * 5000])]
        self.assertLess(len(self.run_on_board()["message"]), 1100)

    def test_only_led_tasks_use_the_pin_spy(self):
        for number, watched in ((1, False), (2, True)):
            self.start(TASKS[number])
            with patch.object(tools, "run_safely", wraps=loop.run_safely) as run_safely:
                self.run_on_board()
                self.assertEqual(run_safely.call_args.args, (CODE, 5, watched))

    def test_includes_the_led_note(self):
        with patch.object(tools, "led_note", return_value="LED: 5 blinks."):
            self.assertEqual(self.run_on_board()["message"],
                             "Output:\n" + "\n".join(["hello"] * 5) + "\n\nLED: 5 blinks.")


class SubmitTest(ToolsTest):
    def test_uses_the_checker_and_task_time_limit(self):
        self.board.side_effect = [board_run(gap=0), board_run()]
        result = self.submit()
        self.assertEqual(result["outcome"], loop.WRONG_BEHAVIOR)
        self.assertIn("FAIL: expected about 1 second", result["message"])
        self.assertEqual(self.left(result), (14, 9, 4, False))
        self.assertEqual(self.board.call_args.args[1], TASKS[1].timeout)

        result = self.submit(CODE + "  # fixed")
        self.assertEqual((result["outcome"], result["message"]), (loop.PASS, "PASS"))
        self.assertEqual(self.left(result), (13, 8, 3, True))
        self.assertEqual(self.run_file.final_message(), "Run over: passed on submission 2.")

    def test_a_pass_still_counts_if_the_board_then_gets_stuck(self):
        self.board.side_effect = [board_run(recovery=runner.FAILED)]
        self.assertEqual(self.submit()["outcome"], loop.PASS)
        self.assertEqual(self.ended(), ("passed", "pass"))


    def test_timeout_feedback_repeats_the_task(self):
        self.board.side_effect = [board_run(runner.TIMEOUT, texts=["hi"])]
        result = self.submit()
        self.assertEqual((result["outcome"], result["message"]), (
            loop.TIMEOUT, "TIMEOUT: the program was still running after 10 s.\n"
                          f"The task is: {TASKS[1].prompt}\nLast output:\nhi"))


class LimitTest(ToolsTest):
    def test_no_tool_can_skip_the_safety_filter(self):
        result = self.run_on_board(BLOCKED_CODE)
        self.assertEqual((result["outcome"], self.left(result)),
                         (loop.BLOCKED, (14, 10, 5, False)))
        result = self.submit(BLOCKED_CODE)
        self.assertEqual((result["outcome"], self.left(result)),
                         (loop.BLOCKED, (13, 10, 4, False)))
        result = self.run_on_board("print(")
        self.assertEqual((result["outcome"], self.left(result)),
                         (loop.SYNTAX, (12, 10, 4, False)))
        self.board.assert_not_called()

    def test_empty_code_only_uses_a_tool_request(self):
        for number, use in enumerate((self.submit, self.run_on_board), start=1):
            result = use(" \n")
            self.assertEqual((result["outcome"], self.left(result)),
                             (tools.INVALID, (15 - number, 10, 5, False)))

    def test_the_run_ends_after_five_submissions(self):
        results = [self.submit(BLOCKED_CODE) for _ in range(6)]
        self.assertEqual([r["run_over"] for r in results[:5]], [False] * 4 + [True])
        self.assertEqual(results[5]["outcome"], tools.RUN_OVER)
        self.assertEqual(self.ended(), ("failed", "submissions"))

    def test_the_run_ends_after_ten_board_runs_including_submit(self):
        self.board.side_effect = lambda program, seconds: board_run(gap=0)
        results = [self.submit()] + [self.run_on_board() for _ in range(9)]
        self.assertEqual(self.left(results[-2]), (6, 1, 4, False))
        self.assertEqual(self.left(results[-1]), (5, 0, 4, True))
        self.assertEqual(self.submit()["outcome"], tools.RUN_OVER)
        self.assertEqual(self.board.call_count, 10)

    def test_no_tool_works_after_the_run_ends(self):
        self.submit()
        for use in (self.submit, self.run_on_board):
            self.assertEqual(use()["outcome"], tools.RUN_OVER)
        self.assertEqual(self.board.call_count, 1)


class RequestTest(ToolsTest):
    """Each saved request runs once, and nothing else runs."""

    def test_a_repeated_request_gets_the_same_result_without_running_again(self):
        first = self.run_on_board()
        before = self.run_file.read()
        self.assertEqual(self.send("run_on_board", code=CODE, seconds=5.0), first)
        self.assertEqual(self.board.call_count, 1)
        self.assertEqual(self.run_file.read(), before)

    def test_a_lost_pass_can_still_be_sent_again(self):
        first = self.submit()
        self.assertEqual(self.send("submit", code=CODE), first)
        self.assertEqual((self.board.call_count, first["outcome"]), (1, loop.PASS))

    def test_the_same_code_can_run_again_with_a_new_request(self):
        self.run_on_board()
        self.assertEqual(self.left(self.run_on_board()), (13, 8, 5, False))
        self.assertEqual(self.board.call_count, 2)

    def test_a_request_that_was_not_saved_is_refused(self):
        self.run_on_board()
        before = self.run_file.read()
        for request_id in ("made_up", "", "None"):
            result = tools.run_on_board(request_id, CODE, 5)
            self.assertEqual(result["outcome"], tools.REFUSED)
        self.assertEqual((self.board.call_count, self.run_file.read()), (1, before))

    def test_a_request_from_an_older_run_is_refused(self):
        self.request_id = self.save("submit", code=CODE)
        self.start(TASKS[1])
        self.assertEqual(self.send("submit", code=CODE)["outcome"], tools.REFUSED)
        self.board.assert_not_called()

    def test_nothing_runs_without_an_active_run(self):
        self.request_id = self.save("submit", code=CODE)
        (config.RUNS_DIR / ".active").unlink()
        self.assertEqual(self.send("submit", code=CODE)["outcome"], tools.REFUSED)
        self.board.assert_not_called()

    def test_a_request_that_changed_never_runs(self):
        cases = (lambda: self.send("submit", code="other"),
                 lambda: self.send("run_on_board", code=CODE, seconds=5))
        for send in cases:
            self.start(TASKS[1])
            self.request_id = self.save("submit", code=CODE)
            self.assertEqual(send()["outcome"], loop.HARNESS_ERROR)
            self.assertEqual(self.ended(), ("harness_error", "system_problem"))

        # If it already finished, its result stays the same.
        self.start(TASKS[1])
        self.submit(BLOCKED_CODE)
        before = self.run_file.read()
        self.assertEqual(self.send("submit", code="other")["outcome"], tools.REFUSED)
        self.assertEqual(self.run_file.read(), before)
        self.board.assert_not_called()

    def test_an_unfinished_request_never_runs_again(self):
        self.request_id = self.save("submit", code=CODE)
        self.run_file.start_request(self.request_id, "submit", {"code": CODE})
        result = self.send("submit", code=CODE)
        self.assertEqual(result["outcome"], loop.HARNESS_ERROR)
        self.assertIn("never finished", result["message"])
        self.assertEqual(self.ended(), ("harness_error", "system_problem"))
        self.board.assert_not_called()
        self.recover_board.assert_called_once()  # in case its code was still running
        self.assertEqual(self.send("submit", code=CODE), result)
        self.recover_board.assert_called_once()


class RecoveryTest(ToolsTest):
    """Stuck recovery, rule 1."""

    def test_a_failed_request_does_not_run_again(self):
        self.board.side_effect = lambda program, seconds: board_run(gap=0)
        first = self.submit()
        for number in (2, 3):
            again = self.submit()
            self.assertEqual(again["outcome"], first["outcome"])
            self.assertEqual(again["message"], "This is a repeat of request 1, which failed. "
                                               f"It didn't run again.\n{first['message']}")
            self.assertEqual(self.left(again), (15 - number, 9, 5 - number, False))
        self.assertEqual(self.board.call_count, 1)
        saved = self.run_file.read()["requests"]
        self.assertEqual([(r["rule"], r["repeat_of"]) for r in saved],
                         [(None, None), (1, 1), (1, 1)])

    def test_only_exact_copies_of_failed_requests_are_repeats(self):
        self.run_on_board()  # the code ran, so it's fine to run it again
        self.run_on_board()
        self.board.side_effect = lambda program, seconds: board_run(runner.ERROR)
        self.run_on_board("x", 5)
        self.run_on_board("x", 6)
        self.run_on_board("y", 5)
        self.submit("x")
        self.assertEqual(self.board.call_count, 6)

    def test_recovery_can_be_turned_off(self):
        self.start(TASKS[1], recovery=False)
        self.board.side_effect = lambda program, seconds: board_run(gap=0)
        self.assertEqual(self.submit()["message"], self.submit()["message"])
        self.assertEqual(self.board.call_count, 2)


class SystemProblemTest(ToolsTest):
    def test_a_harness_problem_ends_the_run_without_using_a_submission(self):
        usb = board_run(runner.HARNESS_ERROR, error="USB unplugged", recovery=runner.FAILED)
        stuck = board_run(gap=0, recovery=runner.FAILED)
        for board, message in ((usb, "USB unplugged"), (stuck, tools.BOARD_STUCK)):
            for use in (self.submit, self.run_on_board):
                with self.subTest(message=message):
                    self.start(TASKS[1])
                    self.board.side_effect = [board]
                    result = use()
                    self.assertEqual((result["outcome"], result["message"]),
                                     (loop.HARNESS_ERROR, message))
                    self.assertEqual(self.left(result), (14, 9, 5, True))
                    self.assertEqual(self.ended(), ("harness_error", "system_problem"))

    def test_a_mistake_in_our_code_is_a_system_problem(self):
        with patch.object(tools, "judge", side_effect=KeyError("oops")):
            result = self.submit()
        self.assertEqual((result["outcome"], self.left(result)[2]), (loop.HARNESS_ERROR, 5))
        self.assertIn("KeyError", result["message"])


class EvidenceTest(ToolsTest):
    def test_saves_the_code_output_and_result(self):
        self.submit()
        self.assertEqual(self.read("code.py"), CODE)
        self.assertIn("[  1.00 s] hello", self.read("output.txt"))
        result = json.loads(self.read("result.json"))
        self.assertEqual((result["outcome"], result["run"]["recovery"]), ("pass", "soft_reset"))
        self.assertGreaterEqual(result["seconds"], 0)
        self.assertFalse((self.run_file.folder / "request_01/led.csv").exists())

    def test_saves_the_led_readings(self):
        self.start(TASKS[2])
        board = board_run()
        board.led = [LedReading(0, 0), LedReading(50, 1)]
        with patch.object(tools, "run_safely", return_value=(None, board)):
            self.run_on_board()
        self.assertEqual(self.read("led.csv"), "ms,led\n0,0\n50,1\n")
        self.assertNotIn("led", json.loads(self.read("result.json"))["run"])

    def test_blocked_code_is_saved_but_has_no_output(self):
        self.submit(BLOCKED_CODE)
        self.assertEqual(self.read("code.py"), BLOCKED_CODE)
        self.assertFalse((self.run_file.folder / "request_01/output.txt").exists())
        self.assertIsNone(json.loads(self.read("result.json"))["run"])


# A separate copy of the server's tools with a fake board. It logs each board run.
SERVER_COPY = """
    import json, sys, time
    from harness import runner, tools
    from harness.runner import OutputLine, RunResult

    log, request_id, wait = sys.argv[1], sys.argv[2], float(sys.argv[3])

    def write(text):
        with open(log, "a") as file:
            print(text, file=file, flush=True)

    def run_code(program, seconds):
        write("start")
        time.sleep(wait)
        write("end")
        return RunResult(runner.OK, [OutputLine(0, "hi")], recovery=runner.SOFT_RESET)

    runner.run_code = run_code
    runner.recover_board = lambda: write("reset")
    print(json.dumps(tools.run_on_board(request_id, "print('hello')", 5)))
    """


class ServerCopiesTest(ToolsTest):
    def setUp(self):
        super().setUp()
        self.log = config.RUNS_DIR.parent / "log.txt"

    def copy(self, request_id, wait=0.5):
        return start_program(SERVER_COPY, self.log, request_id, wait)

    def results(self, *programs):
        return [json.loads(p.communicate(timeout=30)[0]) for p in programs]

    def test_two_copies_run_the_same_request_only_once(self):
        request_id = self.save("run_on_board", code=CODE, seconds=5)
        first, second = self.results(self.copy(request_id), self.copy(request_id))
        self.assertEqual(self.log.read_text().split(), ["start", "end"])
        self.assertEqual((first, first["outcome"]), (second, "finished"))
        self.assertEqual(self.used(), (1, 1, 0))

    def test_two_copies_never_use_the_board_at_the_same_time(self):
        ids = [self.save("run_on_board", code=CODE, seconds=5) for _ in range(3)]
        results = self.results(*[self.copy(request_id) for request_id in ids])
        self.assertEqual(self.log.read_text().split(), ["start", "end"] * 3)
        self.assertEqual(sorted(r["board_runs_left"] for r in results), [7, 8, 9])

    def test_the_limits_stay_the_same_after_the_server_restarts(self):
        for left in (9, 8):  # each copy starts from nothing, like a restarted server
            request_id = self.save("run_on_board", code=CODE, seconds=5)
            [result] = self.results(self.copy(request_id, wait=0))
            self.assertEqual(result["board_runs_left"], left)

    def test_a_request_is_not_run_again_if_its_server_was_force_stopped(self):
        request_id = self.save("run_on_board", code=CODE, seconds=5)
        first = self.copy(request_id, wait=60)
        while not self.log.exists() or "start" not in self.log.read_text():
            self.assertIsNone(first.poll())
        with self.assertRaises(runfile.Busy):  # start_run.py can't replace it yet
            runfile.create_run(TASKS[1], 42, config.MODEL_FILE, self.reset_board)
        first.kill()
        first.communicate()

        [result] = self.results(self.copy(request_id))
        self.assertEqual(result["outcome"], loop.HARNESS_ERROR)
        self.assertEqual(self.log.read_text().split(), ["start", "reset"])
        self.assertEqual(self.ended(), ("harness_error", "system_problem"))


if __name__ == "__main__":
    import unittest
    unittest.main()
