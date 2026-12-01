"""Task checker tests that use made-up board output. These don't need the board."""

import unittest

from harness.runner import OK, LedReading, OutputLine, RunResult, ScreenReading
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


def screen_run(*pictures):
    """Make screen readings from (ms, text, text, ...) items, like the driver does."""
    return RunResult(OK, screens=[ScreenReading(0, [])] + [
        ScreenReading(ms, [[text, 0, 16 * i] for i, text in enumerate(texts)])
        for ms, *texts in pictures])


class ScreenTasksTest(unittest.TestCase):
    def assert_results(self, number, passed, cases):
        for pictures in cases:
            with self.subTest(task=number, pictures=pictures):
                verdict = TASKS[number].check(screen_run(*pictures))
                self.assertEqual(verdict.passed, passed, verdict.message)

    def test_hello_must_be_the_only_text_left_on_the_screen(self):
        self.assert_results(8, True, [[(100, "HELLO")], [(50, "x"), (100, "HELLO")]])
        self.assert_results(8, False, [[], [(100, "hello")], [(100, "HELLO", "WORLD")],
                                       [(100, "HELLO"), (900,)], [(100, "HELL")]])
        self.assertFalse(TASKS[8].check(run_with((0, "HELLO"))).passed)

    def test_the_countdown_needs_every_number_and_the_right_timing(self):
        numbers = "543210"
        good = [(i * 1030, n) for i, n in enumerate(numbers)]
        blanks = [p for i, n in enumerate(numbers) for p in ((i * 1000 - 30,), (i * 1000, n))]
        again = [p for i, n in enumerate(numbers) for p in ((i * 1000, n), (i * 1000 + 500, n))]
        self.assert_results(10, True, [good, blanks, again, [*good, (7000,)]])
        self.assert_results(10, False, [
            [], good[:-1], good[::-1], [(i * 500, n) for i, n in enumerate(numbers)],
            [(i * 1300, n) for i, n in enumerate(numbers)], [(0, *numbers)], [*good, (6200, "done")]])


class Task9Test(unittest.TestCase):
    def check(self, texts, *steps):
        run = led_run(*steps)
        run.lines = [OutputLine(i, text) for i, text in enumerate(texts)]
        return TASKS[9].check(run).passed

    def test_needs_the_numbers_and_one_blink_for_each(self):
        numbers, blinks = [str(n) for n in range(1, 11)], [(0, 100)] + [(1, 500), (0, 500)] * 10
        self.assertTrue(self.check(numbers, *blinks))
        self.assertTrue(self.check(numbers, (0, 100), *[(1, 200), (0, 800)] * 10))
        for texts, steps in ((numbers, blinks[:-2]), (numbers, [(0, 500)]),
                             (numbers[:-1], blinks), ([" ".join(numbers)], blinks),
                             ([str(n) for n in range(10)], blinks),
                             (numbers, [(0, 100)] + [(1, 250), (0, 250)] * 10)):
            with self.subTest(texts=texts, steps=len(steps)):
                self.assertFalse(self.check(texts, *steps))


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

    def test_feedback_says_what_the_led_did_without_explaining_the_goal(self):
        start = "FAIL: expected the LED to blink at 1 Hz for 5 seconds, saw "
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
        self.assertEqual(verdict.message, start + "the last blink stay on for 2.00 seconds")


S, L = 200, 600  # ms


def blink_steps(*lengths, gap=200):
    """Make steps for led_run(): blinks of these lengths with the same gap after each."""
    return [step for length in lengths for step in ((1, length), (0, gap))]


class Task3Test(unittest.TestCase):
    SOS = (S, S, S, L, L, L, S, S, S)

    def verdicts(self, steps):
        """Check the same blinks with the spy's first reading at different times."""
        for first_reading in (0, 17, 49):
            with self.subTest(steps=steps, first_reading=first_reading):
                yield TASKS[3].check(led_run((0, 60), *steps, first_reading=first_reading))

    def test_uses_the_pin_spy(self):
        self.assertTrue(TASKS[3].watch_led)

    def test_passes_sos(self):
        s, o = blink_steps(S, S, S), blink_steps(L, L, L)
        cases = {
            "even gaps": blink_steps(*self.SOS),
            "longer gaps between letters": s + [(0, 400)] + o + [(0, 400)] + s,
            "long gaps everywhere": blink_steps(*self.SOS, gap=500),
            "a little slow": blink_steps(*[n + 40 for n in self.SOS], gap=240),
            "a little fast": blink_steps(*[n - 40 for n in self.SOS], gap=160),
            "still on at the end": blink_steps(*self.SOS)[:-1],
        }
        for name, steps in cases.items():
            for verdict in self.verdicts(steps):
                self.assertTrue(verdict.passed, f"{name}: {verdict.message}")

    def test_fails_wrong_patterns(self):
        cases = {
            "OSO": (L, L, L, S, S, S, L, L, L),
            "SOO": (S, S, S, L, L, L, L, L, L),
            "only S": (S, S, S),
            "missing the last blink": self.SOS[:-1],
            "one extra blink": self.SOS + (S,),
            "sent twice": self.SOS * 2,
            "all short": (S,) * 9,
            "all long": (L,) * 9,
        }
        for name, lengths in cases.items():
            for verdict in self.verdicts(blink_steps(*lengths)):
                self.assertFalse(verdict.passed, name)
                self.assertTrue(verdict.message.startswith(
                    "FAIL: expected SOS in Morse code, saw short" if lengths[0] == S
                    else "FAIL: expected SOS in Morse code, saw long"))

    def test_fails_wrong_blink_lengths(self):
        for wrong in (40, 360, 440, 760, 1200):
            for place in (0, 4, 8):
                lengths = list(self.SOS)
                lengths[place] = wrong
                for verdict in self.verdicts(blink_steps(*lengths)):
                    self.assertFalse(verdict.passed, f"blink {place + 1} is {wrong} ms")

    def test_fails_gaps_that_are_too_short(self):
        for gap in (10, 40):
            for verdict in self.verdicts(blink_steps(*self.SOS, gap=gap)):
                self.assertFalse(verdict.passed, f"gap is {gap} ms")

        # One short gap is enough to fail, and the feedback says where it is.
        steps = blink_steps(*self.SOS)
        steps[7] = (0, 50)  # the gap after blink 4
        self.assertEqual(TASKS[3].check(led_run(*steps)).message,
                         "FAIL: expected the LED to be off for at least 200 ms between blinks, "
                         "saw about 50 ms off after blink 4")

    def test_ignores_what_the_program_prints(self):
        run = led_run((0, 5000))
        run.lines = [OutputLine(0, "... --- ...")]
        self.assertFalse(TASKS[3].check(run).passed)

        run = led_run(*blink_steps(*self.SOS))
        run.lines = [OutputLine(0, "anything")]
        self.assertTrue(TASKS[3].check(run).passed)

    def test_feedback_says_what_the_led_did_without_giving_the_answer(self):
        cases = {
            "SOS in Morse code, saw no blinks (the LED never turned on)": [(0, 5000)],
            "SOS in Morse code, saw long, short, long": blink_steps(L, S, L),
            "SOS in Morse code, saw " + ", ".join(["long"] * 12) + ", ...":
                blink_steps(*[L] * 13),
            "every blink to last about 200 ms (short) or 600 ms (long), "
            "saw blink 2 last about 1000 ms": blink_steps(S, 1000, S),
        }
        for text, steps in cases.items():
            with self.subTest(text):
                # The whole message is checked, so nothing extra can give away the answer.
                self.assertEqual(TASKS[3].check(led_run(*steps)).message,
                                 "FAIL: expected " + text)


class Task4Test(unittest.TestCase):
    # Written out here, not copied from t04_primes.py, so a mistake there fails.
    PRIMES = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47,
              53, 59, 61, 67, 71, 73, 79, 83, 89, 97]
    START = "FAIL: expected the prime numbers below 100, one per line and nothing else, saw "

    def check(self, *lines):
        return TASKS[4].check(run_with(*[(0, str(line)) for line in lines]))

    def test_does_not_need_the_pin_spy(self):
        self.assertFalse(TASKS[4].watch_led)

    def test_passes_the_exact_primes(self):
        self.assertTrue(self.check(*self.PRIMES).passed)
        self.assertTrue(self.check("", *[f" {prime} " for prime in self.PRIMES], "").passed)

    def test_fails_anything_else(self):
        primes = self.PRIMES
        cases = {
            "no output": [],
            "includes 1": [1, *primes],
            "missing 2": primes[1:],
            "missing 97": primes[:-1],
            "includes 9": sorted([*primes, 9]),
            "includes 101": [*primes, 101],
            "9 instead of 7": [9 if prime == 7 else prime for prime in primes],
            "printed twice": primes * 2,
            "one number repeated": [2, *primes],
            "backward": primes[::-1],
            "a list on one line": [primes],
            "commas on one line": [", ".join(map(str, primes))],
            "a title": ["Primes:", *primes],
            "a message at the end": [*primes, "done"],
            "words on each line": [f"{prime} is prime" for prime in primes],
            "decimals": [f"{prime}.0" for prime in primes],
        }
        for name, lines in cases.items():
            with self.subTest(name):
                verdict = self.check(*lines)
                self.assertFalse(verdict.passed)
                self.assertTrue(verdict.message.startswith(self.START))

    def test_feedback_shows_the_output_without_giving_the_answer(self):
        cases = {
            "no output": [],
            "3 line(s): '1', '4', '6'": [1, 4, 6],
            "1 line(s): '[1, 4]'": [[1, 4]],
            "1 line(s): '" + "x" * 40 + "...'": ["x" * 41],
            "31 line(s): " + ", ".join(["'1'"] * 30) + ", ...": [1] * 31,
        }
        for saw, lines in cases.items():
            with self.subTest(saw):
                # The whole message is checked, so nothing extra can give away the answer.
                self.assertEqual(self.check(*lines).message, self.START + saw)


if __name__ == "__main__":
    unittest.main()
