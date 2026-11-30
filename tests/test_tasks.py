"""Task checker tests that use made-up board output. These don't need the board."""

import unittest

from harness.runner import OK, OutputLine, RunResult
from tasks import TASKS


def run_with(*lines):
    """Make a finished run from (time, text) pairs."""
    return RunResult(OK, [OutputLine(t, text) for t, text in lines])


class Task1Test(unittest.TestCase):
    def check(self, *lines):
        return TASKS[1].check(run_with(*lines))

    def test_passes_five_hellos_one_second_apart(self):
        self.assertTrue(self.check(*[(0.04 + i, "hello") for i in range(5)]).passed)
        self.assertTrue(self.check(*[(i * 1.15, "hello") for i in range(5)]).passed)
        self.assertTrue(self.check(*[(i, "hello ") for i in range(5)], (5, "")).passed)

    def test_fails_wrong_output(self):
        cases = {
            "no output": [],
            "4 lines": [(i, "hello") for i in range(4)],
            "6 lines": [(i, "hello") for i in range(6)],
            "an extra line": [(i, "hello") for i in range(5)] + [(5, "done")],
            "capital H": [(i, "Hello") for i in range(5)],
            "all on one line": [(0, "hello" * 5)],
        }
        for name, lines in cases.items():
            with self.subTest(name):
                verdict = self.check(*lines)
                self.assertFalse(verdict.passed)
                self.assertTrue(verdict.message.startswith("FAIL: expected exactly 5 lines"))

    def test_fails_wrong_timing(self):
        for gap in (0, 0.5, 0.75, 1.25, 2):
            with self.subTest(gap=gap):
                self.assertFalse(self.check(*[(i * gap, "hello") for i in range(5)]).passed)
        # One wrong gap is enough to fail, and the feedback says which one.
        verdict = self.check(*[(t, "hello") for t in (0, 1, 2, 2.1, 3.1)])
        self.assertEqual(verdict.message, "FAIL: expected about 1 second between lines, "
                                          "saw 0.10 seconds between lines 3 and 4")


if __name__ == "__main__":
    unittest.main()
