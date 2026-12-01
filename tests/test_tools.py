"""Board tool tests that use a fake board. These don't need the mcp package."""

import unittest
from unittest.mock import patch

from harness import config, loop, runner, tools
from harness.runner import OutputLine, RunResult
from harness.tools import BoardTools
from tasks import TASKS

CODE = "print('hello')"
BLOCKED_CODE = "import os"


def board_run(status=runner.OK, gap=1.0, texts=("hello",) * 5, error="",
              recovery=runner.SOFT_RESET):
    lines = [OutputLine(i * gap, text) for i, text in enumerate(texts)]
    return RunResult(status, lines, error=error, recovery=recovery)


class ToolsTest(unittest.TestCase):
    def setUp(self):
        change = patch.object(runner, "run_code")
        self.board = change.start()
        self.board.side_effect = lambda program, seconds: board_run()
        self.addCleanup(change.stop)
        self.tools = BoardTools(TASKS[1])

    def left(self, result):
        return result.board_runs_left, result.submissions_left, result.run_over

    # --- run_on_board ---

    def test_run_on_board_says_what_happened_without_grading(self):
        self.board.side_effect = [board_run(texts=["a", "b"]), board_run(texts=[])]
        with patch.object(tools, "judge") as judge:
            first = self.tools.run_on_board(CODE, 5)
            second = self.tools.run_on_board(CODE, 5)
        judge.assert_not_called()
        self.assertEqual((first.outcome, first.message), (tools.FINISHED, "Output:\na\nb"))
        self.assertEqual(second.message, "Output:\n(none)")
        self.assertEqual(self.left(second), (config.MAX_BOARD_RUNS - 2, 5, False))
        self.assertEqual(self.board.call_args.args[1], 5)

    def test_run_on_board_reports_errors_and_timeouts(self):
        self.board.side_effect = [
            board_run(runner.ERROR, texts=["Traceback", "NameError: x"], error="NameError: x"),
            board_run(runner.TIMEOUT, texts=["still going"]),
        ]
        result = self.tools.run_on_board(CODE, 5)
        self.assertEqual((result.outcome, result.message),
                         (tools.ERROR, "Output:\nTraceback\nNameError: x"))
        result = self.tools.run_on_board(CODE, 2.5)
        self.assertEqual((result.outcome, result.message), (
            loop.TIMEOUT,
            "TIMEOUT: the program was still running after 2.5 s.\nOutput:\nstill going"))

    def test_run_on_board_checks_the_time_limit(self):
        for seconds in (0, 0.5, -1, 15.1, float("nan"), float("inf")):
            with self.subTest(seconds=seconds):
                result = self.tools.run_on_board(CODE, seconds)
                self.assertEqual(result.outcome, tools.INVALID)
                self.assertEqual(self.left(result), (10, 5, False))
        self.board.assert_not_called()
        for seconds in (1, 15):
            self.assertEqual(self.tools.run_on_board(CODE, seconds).outcome, tools.FINISHED)

    def test_long_output_is_shortened(self):
        self.board.side_effect = [board_run(texts=["x" * 5000])]
        self.assertLess(len(self.tools.run_on_board(CODE, 5).message), 1100)

    def test_only_led_tasks_use_the_pin_spy(self):
        for number, watched in ((1, False), (2, True)):
            with patch.object(tools, "run_safely", wraps=loop.run_safely) as run_safely:
                BoardTools(TASKS[number]).run_on_board(CODE, 5)
                self.assertEqual(run_safely.call_args.args, (CODE, 5, watched))

    # --- submit ---

    def test_submit_uses_the_checker_and_task_time_limit(self):
        self.board.side_effect = [board_run(gap=0), board_run()]
        result = self.tools.submit(CODE)
        self.assertEqual(result.outcome, loop.WRONG_BEHAVIOR)
        self.assertIn("FAIL: expected about 1 second", result.message)
        self.assertEqual(self.left(result), (9, 4, False))
        self.assertEqual(self.board.call_args.args[1], TASKS[1].timeout)

        result = self.tools.submit(CODE)
        self.assertEqual((result.outcome, result.message), (loop.PASS, "PASS"))
        self.assertEqual(self.left(result), (8, 3, True))

    def test_no_tool_works_after_a_pass(self):
        self.tools.submit(CODE)
        for result in (self.tools.submit(CODE), self.tools.run_on_board(CODE, 5)):
            self.assertEqual(result.outcome, tools.RUN_OVER)
        self.assertEqual(self.board.call_count, 1)

    # --- The safety filter and limits ---

    def test_no_tool_can_skip_the_safety_filter(self):
        result = self.tools.run_on_board(BLOCKED_CODE, 5)
        self.assertEqual((result.outcome, self.left(result)), (loop.BLOCKED, (10, 5, False)))
        result = self.tools.submit(BLOCKED_CODE)
        self.assertEqual((result.outcome, self.left(result)), (loop.BLOCKED, (10, 4, False)))
        result = self.tools.run_on_board("print(", 5)
        self.assertEqual((result.outcome, self.left(result)), (loop.SYNTAX, (10, 4, False)))
        self.board.assert_not_called()

    def test_empty_code_does_not_use_a_submission(self):
        for result in (self.tools.submit(" \n"), self.tools.run_on_board("", 5)):
            self.assertEqual((result.outcome, self.left(result)),
                             (tools.INVALID, (10, 5, False)))

    def test_the_run_ends_after_five_submissions(self):
        results = [self.tools.submit(BLOCKED_CODE) for _ in range(6)]
        self.assertEqual([r.submissions_left for r in results], [4, 3, 2, 1, 0, 0])
        self.assertEqual([r.run_over for r in results], [False] * 4 + [True] * 2)
        self.assertEqual(results[5].outcome, tools.RUN_OVER)

    def test_the_run_ends_after_ten_board_runs_including_submit(self):
        self.board.side_effect = lambda program, seconds: board_run(gap=0)
        results = [self.tools.submit(CODE)]
        results += [self.tools.run_on_board(CODE, 5) for _ in range(9)]
        self.assertEqual(self.left(results[-2]), (1, 4, False))
        self.assertEqual(self.left(results[-1]), (0, 4, True))
        self.assertEqual(self.tools.submit(CODE).outcome, tools.RUN_OVER)
        self.assertEqual(self.board.call_count, 10)

    # --- Problems that are not the model's fault ---

    def test_a_harness_problem_ends_the_run_without_using_a_submission(self):
        usb = board_run(runner.HARNESS_ERROR, error="USB unplugged", recovery=runner.FAILED)
        stuck = board_run(gap=0, recovery=runner.FAILED)
        for run, message in ((usb, "USB unplugged"), (stuck, tools.BOARD_STUCK)):
            for use in (lambda t: t.submit(CODE), lambda t: t.run_on_board(CODE, 5)):
                with self.subTest(message=message):
                    self.board.side_effect = [run]
                    result = use(BoardTools(TASKS[1]))
                    self.assertEqual((result.outcome, result.message),
                                     (loop.HARNESS_ERROR, message))
                    self.assertEqual(self.left(result), (9, 5, True))

    def test_a_pass_still_counts_if_the_board_then_gets_stuck(self):
        self.board.side_effect = [board_run(recovery=runner.FAILED)]
        self.assertEqual(self.tools.submit(CODE).outcome, loop.PASS)

    def test_run_on_board_includes_the_led_note(self):
        with patch.object(tools, "led_note", return_value="LED: 5 blinks."):
            self.assertEqual(self.tools.run_on_board(CODE, 5).message,
                             "Output:\n" + "\n".join(["hello"] * 5) + "\n\nLED: 5 blinks.")


if __name__ == "__main__":
    unittest.main()
