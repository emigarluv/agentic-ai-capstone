"""Tests for the status display and the screen note. They don't use the board."""

import contextlib
import io
import unittest
from unittest.mock import patch

from harness import loop, runfile, runner, status
from harness.runner import RunResult, ScreenReading
from tasks.screen import screen_note
from tests.run_helpers import RunTest

SCREEN_CODE = ("from machine import I2C, Pin\nimport ssd1306\n"
               "s = ssd1306.SSD1306_I2C(128, 64, I2C(0, sda=Pin(21), scl=Pin(22)))\n")


class StatusTest(RunTest):
    def setUp(self):
        super().setUp()
        self.start()
        self.display = status.StatusDisplay(self.run_file)
        for target, name, value in ((runner, "run_code", None), (status.time, "sleep", None)):
            change = patch.object(target, name, return_value=value)
            setattr(self, name, change.start())
            self.addCleanup(change.stop)
        self.run_code.return_value = RunResult(runner.OK, recovery=runner.SOFT_RESET)

    def submit(self, code, outcome="wrong_behavior"):
        request_id = self.save("submit", code=code)
        self.run_file.start_request(request_id, "submit", {"code": code})
        self.run_file.finish_request(request_id, outcome, "", board_runs=1, submissions=1)

    def test_only_updates_when_something_changes(self):
        self.display.update()
        self.display.update()
        self.assertEqual(self.run_code.call_count, 1)
        self.submit("print('model text')")
        self.display.update()
        program = self.run_code.call_args[0][0]
        self.assertIn("['Task 1  Setup A', 'Submissions: 1/5', 'Latest result:', "
                      "'wrong_behavior', 'RUNNING']", program)
        self.assertNotIn("model text", program)
        self.sleep.assert_not_called()

    def test_leaves_the_models_picture_up_for_a_moment(self):
        self.display.update()
        self.submit(SCREEN_CODE)
        self.display.update()
        self.sleep.assert_called_once_with(status.WATCH_TIME)

    def test_every_line_fits_on_the_screen(self):
        data = self.run_file.read()
        outcomes = [v for v in vars(loop).values() if isinstance(v, str) and v.islower()
                    and len(v) < 20 and "\n" not in v]
        self.assertIn("harness_error", outcomes)
        results = ("running", "passed", "failed", "harness_error", "unused")
        for outcome in [*outcomes, "finished", "error", "invalid"]:
            for data["result"] in results:
                data["requests"] = [{"status": "finished", "arguments": {"code": ""},
                                     "result": {"outcome": outcome}}]
                self.assertLessEqual(max(map(len, status.describe(data))), 16)

    def test_a_busy_board_or_broken_screen_never_affects_the_run(self):
        with runfile.hold("board"):
            self.display.update()
        self.run_code.assert_not_called()
        self.run_code.return_value = RunResult(runner.ERROR, error="Traceback\nOSError: 19",
                                               recovery=runner.SOFT_RESET)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.display.update()
            self.submit("x")
            self.display.update()
        self.assertIn("OSError: 19", output.getvalue())
        self.assertEqual(self.run_code.call_count, 1)
        self.assertEqual(self.ended()[0], "running")


class ScreenTest(unittest.TestCase):
    def test_the_note_says_what_the_screen_showed(self):
        def note(*pictures, **fields):
            return screen_note(RunResult(fields.pop("status", runner.OK), screens=[
                ScreenReading(0, texts) for texts in pictures], **fields))
        a, b = [["A", 0, 0]], [["C", 0, 8], ["B", 8, 0], ["A", 0, 0]]
        self.assertEqual(note([], a, a, b, []), 'Screen: "A", then "A", "B", "C", then no text.')
        self.assertEqual(note([]), "Screen: no text.")
        self.assertEqual(note(a, status=runner.TIMEOUT), 'Screen before the timeout: "A".')
        self.assertTrue(note(*[a, []] * 10).endswith(", ...."))
        self.assertEqual((note(), note(a, screen_problem="lost")), ("", ""))

    def test_screen_programs_always_use_the_screen_spy(self):
        for code, used in ((SCREEN_CODE, True), ("print('ssd1306')", False)):
            with patch.object(runner, "run_code", return_value=RunResult(runner.ERROR)) as board:
                loop.run_safely(code, 5)
            self.assertEqual("add_screen(" in board.call_args[0][0], used)

    def test_direct_i2c_commands_never_reach_the_board(self):
        with patch.object(runner, "run_code") as board:
            checked, run = loop.run_safely(SCREEN_CODE + "s.write_cmd(174)", 5)
        self.assertEqual((checked.safe, run), (False, None))
        board.assert_not_called()


if __name__ == "__main__":
    unittest.main()
