"""Task checker tests that use made-up board output. These don't need the board."""

import unittest

from harness.runner import OK, LedReading, OutputLine, RunResult
from tasks import TASKS


def run_with(*lines):
    """Make a finished run from (time, text) pairs."""
    return RunResult(OK, [OutputLine(t, text) for t, text in lines])


def led_run(*steps, first_reading=0):
    """Make the readings the spy would take of an LED, every 50 ms.

    Each step is (value, ms), such as (1, 500) for on for half a second.
    first_reading moves every reading later, because the real spy and the
    model's code don't start at exactly the same time.
    """
    changes, now = [], 0
    for value, length in steps:
        changes.append((now, value))
        now += length
    times = [*range(first_reading, now, 50), now]
    return RunResult(OK, led=[
        LedReading(t, [value for start, value in changes if start <= t][-1]) for t in times])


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


class Task2Test(unittest.TestCase):
    def check(self, *steps, first_reading=0):
        return TASKS[2].check(led_run(*steps, first_reading=first_reading))

    def test_uses_the_pin_spy(self):
        self.assertTrue(TASKS[2].watch_led)

    def test_passes_one_blink_per_second_however_it_is_done(self):
        cases = {
            "half on, half off": [(1, 500), (0, 500)] * 5,
            "short on": [(1, 200), (0, 800)] * 5,
            "long on": [(1, 800), (0, 200)] * 5,
            "starts off, so it ends on": [(0, 500), (1, 500)] * 5,
            "a little slow": [(1, 540), (0, 540)] * 5,
            "a little fast": [(1, 460), (0, 460)] * 5,
        }
        for name, steps in cases.items():
            for first_reading in (0, 17, 49):
                with self.subTest(name, first_reading=first_reading):
                    verdict = self.check((0, 60), *steps, first_reading=first_reading)
                    self.assertTrue(verdict.passed, verdict.message)

    def test_fails_wrong_blinks(self):
        cases = {
            "never on": [(0, 5000)],
            "always on": [(1, 5000)],
            "4 blinks": [(1, 500), (0, 500)] * 4,
            "6 blinks": [(1, 500), (0, 500)] * 6,
            "2 seconds each": [(1, 1000), (0, 1000)] * 5,
            "2 seconds each, stopped at 5 seconds": [(1, 1000), (0, 1000)] * 2 + [(1, 1000)],
            "twice per second": [(1, 250), (0, 250)] * 10,
            "5 blinks, too slow": [(1, 600), (0, 600)] * 5,
            "5 blinks, too fast": [(1, 400), (0, 400)] * 5,
            "one long wait": [(1, 500), (0, 500)] * 4 + [(0, 1000), (1, 500), (0, 500)],
            "the last blink stays on": [(1, 500), (0, 500)] * 4 + [(1, 2000), (0, 100)],
        }
        for name, steps in cases.items():
            for first_reading in (0, 17, 49):
                with self.subTest(name, first_reading=first_reading):
                    verdict = self.check((0, 60), *steps, first_reading=first_reading)
                    self.assertFalse(verdict.passed)

    def test_ignores_what_the_program_prints(self):
        run = led_run((0, 5000))
        run.lines = [OutputLine(i, "LED ON") for i in range(5)]
        self.assertFalse(TASKS[2].check(run).passed)

        run = led_run(*[(1, 500), (0, 500)] * 5)
        run.lines = [OutputLine(0, "anything")]
        self.assertTrue(TASKS[2].check(run).passed)

    def test_feedback_says_what_the_led_did(self):
        start = "FAIL: expected 5 blinks, each starting about 1 second after the one before, saw "
        cases = {
            "no blinks (the LED never turned on)": [(0, 5000)],
            "1 blink": [(1, 5000)],
            "3 blinks. Seconds between their starts: 2.00, 2.00": [(1, 1000), (0, 1000)] * 3,
            "10 blinks. Seconds between their starts: 0.50, 0.50, 0.50, 0.50, 0.50, ...":
                [(1, 250), (0, 250)] * 10,
        }
        for saw, steps in cases.items():
            with self.subTest(saw):
                self.assertEqual(self.check(*steps).message, start + saw)

        verdict = self.check(*[(1, 500), (0, 500)] * 4, (1, 2000), (0, 100))
        self.assertEqual(verdict.message, "FAIL: expected each blink to last less than 1 second, "
                                          "saw the last blink stay on for 2.00 seconds")


if __name__ == "__main__":
    unittest.main()
