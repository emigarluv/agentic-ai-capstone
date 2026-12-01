"""Pin spy tests. The real board/pin_spy.py runs here on a simulated board."""

import contextlib
import io
import sys
import types
import unittest
from unittest.mock import patch

from harness import config, runner, wrapper
from harness.runner import LedReading, OutputLine, RunResult
from tasks.led import Blink, find_blinks, led_note

TAG = wrapper.MARK + "3f9a1c0e"


class FakeBoard:
    """A pretend ESP32. Time only passes when the code calls machine.wait(ms)."""

    def __init__(self):
        self.now = self.led = 0
        self.timer = None  # (period, callback)
        self.timers_used = []
        self.pins_used = []

    def run(self, program):
        board = self

        class Pin:
            def __init__(self, *args):
                board.pins_used.append(args)

            def value(self):
                return board.led

        class Timer:
            PERIODIC = 1

            def __init__(self, number):
                board.timers_used.append(number)

            def init(self, period, mode, callback):
                board.timer = (period, callback)

            def deinit(self):
                # The real board can still have one call waiting at this point.
                _, callback = board.timer
                board.timer = None
                callback(self)

        def wait(ms):
            for _ in range(ms):
                board.now += 1
                if board.timer and board.now % board.timer[0] == 0:
                    board.timer[1](None)

        machine = types.ModuleType("machine")
        machine.Pin, machine.Timer, machine.wait = Pin, Timer, wait
        machine.set_led = lambda value: setattr(board, "led", value)
        clock = types.ModuleType("time")
        clock.ticks_ms = lambda: board.now
        clock.ticks_diff = lambda a, b: a - b

        output, status, error = io.StringIO(), runner.OK, ""
        with patch.dict(sys.modules, machine=machine, time=clock), \
                contextlib.redirect_stdout(output):
            try:
                exec(compile(program, "<stdin>", "exec"), {"bdev": "storage"})
            except Exception as e:
                status, error = runner.ERROR, repr(e)
        lines = [OutputLine(0, text) for text in output.getvalue().splitlines()]
        return RunResult(status, lines, error=error)


def run_code(code, watch_led=True):
    board = FakeBoard()
    program, tag = wrapper.wrap(code, watch_led)
    run = board.run(program)
    wrapper.unwrap(run, tag)
    return run, board


def texts(run):
    return [line.text for line in run.lines]


def make_run(*lines, status=runner.OK):
    return RunResult(status, [OutputLine(i, text) for i, text in enumerate(lines)])


class SpyOnFakeBoardTest(unittest.TestCase):
    def test_reads_the_pin_every_50_ms_including_the_start_and_end(self):
        run, board = run_code("import machine\nmachine.set_led(1)\nmachine.wait(120)\n"
                              "machine.set_led(0)\nmachine.wait(60)")
        self.assertEqual([(r.ms, r.value) for r in run.led],
                         [(0, 0), (50, 1), (100, 1), (150, 0), (180, 0)])
        self.assertEqual((run.led_problem, run.lines), ("", []))
        self.assertEqual(board.timers_used, [config.SPY_TIMER])

    def test_only_reads_the_pin_and_never_sets_it_up(self):
        _, board = run_code("pass")
        self.assertEqual(board.pins_used, [(config.LED_PIN,)])

    def test_the_model_cannot_use_the_spys_timer(self):
        self.assertNotIn(config.SPY_TIMER, config.ALLOWED_TIMERS)

    def test_readings_are_kept_and_the_spy_stops_after_a_crash(self):
        run, board = run_code("import machine\nmachine.wait(100)\n1 / 0")
        self.assertEqual(run.status, runner.ERROR)
        self.assertEqual([r.ms for r in run.led], [0, 50, 100, 100])
        self.assertIsNone(board.timer)

    def test_model_lines_are_put_back_together(self):
        run, _ = run_code("import machine\nprint('hel', end='')\nmachine.wait(120)\n"
                          "print('lo')\nprint()\nprint('end', end='')")
        self.assertEqual(texts(run), ["hello", "", "end"])
        self.assertEqual((len(run.led), run.led_problem), (4, ""))

    def test_the_code_runs_exactly_as_written_in_its_own_names(self):
        code = ("text = 'quote\\' \"two\" \\\\ café \U0001f600'\n"
                "print(text)\n"
                "print('''a\nb''')\n"
                "print(sorted(n for n in dir() if n not in ('__builtins__', 'text')))\n")
        for watch_led in (True, False):
            with self.subTest(watch_led=watch_led):
                run, _ = run_code(code, watch_led)
                self.assertEqual(texts(run), ["quote' \"two\" \\ café \U0001f600",
                                              "a", "b", "['__name__']"])

    def test_the_spy_is_not_sent_unless_needed(self):
        program, tag = wrapper.wrap("pass", watch_led=False)
        self.assertEqual((tag, "Timer" in program), ("", False))

    def test_the_tag_is_new_for_every_run(self):
        self.assertEqual(len({wrapper.wrap("pass", True)[1] for _ in range(20)}), 20)


class UnwrapTest(unittest.TestCase):
    def test_fake_readings_stay_in_the_normal_output(self):
        run = make_run(f"{TAG} PIN:0 0", "PIN:1 50", "ffffffff PIN:1 50",
                       f"{TAG} PIN:1 50 x", f"{TAG} END 1")
        wrapper.unwrap(run, TAG)
        self.assertEqual(run.led, [LedReading(0, 0)])
        self.assertEqual(texts(run), ["PIN:1 50", "ffffffff PIN:1 50", f"{TAG} PIN:1 50 x"])

    def test_missing_readings_are_never_trusted(self):
        cases = {
            "didn't finish": [f"{TAG} PIN:0 0"],
            "sent 3 readings, but 2 arrived":
                [f"{TAG} PIN:0 0", f"{TAG} PIN:0 50", f"{TAG} END 3"],
            "had a 151 ms gap": [f"{TAG} PIN:0 0", f"{TAG} PIN:0 151", f"{TAG} END 2"],
            "had a -10 ms gap": [f"{TAG} PIN:0 50", f"{TAG} PIN:0 40", f"{TAG} END 2"],
        }
        for problem, lines in cases.items():
            with self.subTest(problem):
                run = make_run(*lines)
                wrapper.unwrap(run, TAG)
                self.assertIn(problem, run.led_problem)

        run = make_run(f"{TAG} PIN:0 0", f"{TAG} PIN:0 150", f"{TAG} END 2")
        wrapper.unwrap(run, TAG)
        self.assertEqual(run.led_problem, "")  # exactly at the limit is fine

    def test_a_timeout_can_cut_off_the_last_reading(self):
        # It can be cut off anywhere, even after the first character.
        line = f"{TAG} PIN:1 100"
        cases = [(line[:n], ["hi"]) for n in range(1, len(TAG) + 6)]
        cases += [("part" + cut, ["hi", "part"]) for cut, _ in cases]
        cases.append(("c", ["hi", "c"]))  # the program really printed this
        for last, expected in cases:
            with self.subTest(last):
                run = make_run("hi", f"{TAG} PIN:1 50", last, status=runner.TIMEOUT)
                wrapper.unwrap(run, TAG)
                self.assertEqual((run.led, texts(run)), ([LedReading(50, 1)], expected))
                self.assertEqual(run.led_problem, "")

    def test_errors_show_only_the_models_code(self):
        harness = ['  File "<stdin>", line 60, in <module>',
                   '  File "<stdin>", line 45, in run_with_spy']
        model = ['  File "<string>", line 3, in <module>', "ZeroDivisionError: divide by zero"]
        error = [wrapper.TRACEBACK, *harness, *model]
        for tag, start in ((TAG, ["half", f"{TAG} PIN:0 0", f"{TAG} END 1"]), ("", ["half"])):
            with self.subTest(tag=tag):
                run = make_run(*start, *error, status=runner.ERROR)
                run.error = "\n".join(error)
                wrapper.unwrap(run, tag)
                self.assertEqual(run.error, "\n".join([wrapper.TRACEBACK, *model]))
                self.assertEqual(texts(run), ["half", wrapper.TRACEBACK, *model])

    def test_an_unfinished_line_is_not_joined_to_the_error(self):
        run = make_run(f"half{TAG} PIN:0 0", f"{TAG} END 1", wrapper.TRACEBACK,
                       status=runner.ERROR)
        wrapper.unwrap(run, TAG)
        self.assertEqual(texts(run), ["half", wrapper.TRACEBACK])


class FindBlinksTest(unittest.TestCase):
    def test_finds_every_blink(self):
        cases = {
            "": [],
            "...": [],
            ".##.#.": [Blink(50, 150), Blink(200, 250)],
            "##.": [Blink(0, 100)],
            ".##": [Blink(50, 100)],  # still on at the end
        }
        for drawing, blinks in cases.items():
            with self.subTest(drawing):
                readings = [LedReading(i * 50, int(c == "#")) for i, c in enumerate(drawing)]
                self.assertEqual(find_blinks(readings), blinks)
        self.assertEqual(Blink(50, 150).length, 100)


class LedNoteTest(unittest.TestCase):
    def run_with(self, *lengths, status=runner.OK, **fields):
        """Make readings that start off, then turn on and off for these lengths in ms."""
        values = [0]
        for i, length in enumerate(lengths):
            values += [(i + 1) % 2] * (length // 50)
        readings = [LedReading(i * 50, value) for i, value in enumerate(values)]
        return RunResult(status, led=readings, **fields)

    def test_says_what_the_led_did(self):
        sos = [n for on in (200, 200, 200, 600, 600, 600, 200, 200, 200) for n in (on, 200)]
        uneven = [200, 200, 200, 600] * 7
        cases = {
            "LED: no blinks (it never turned on).": [0, 500],
            "LED: 1 blink, on for about 0.5 seconds.": [500, 500],
            "LED: 5 blinks, about 1 second apart.": [500, 500] * 5,
            "LED: 5 blinks, about 2 seconds apart.": [1000, 1000] * 5,
            "LED: 10 blinks, about 0.5 seconds apart.": [250, 250] * 10,
            "LED: 9 blinks, on for about 200, 200, 200, 600, 600, 600, 200, 200, 200 ms.": sos,
            "LED: 14 blinks, on for about " + ", ".join(["200"] * 12) + ", ... ms.": uneven,
        }
        for note, lengths in cases.items():
            with self.subTest(note):
                self.assertEqual(led_note(self.run_with(*lengths)), note)

    def test_rounds_to_the_time_between_readings(self):
        run = self.run_with(*[500, 500] * 5)
        for reading in run.led[15:]:
            reading.ms += 20
        self.assertEqual(led_note(run), "LED: 5 blinks, about 1 second apart.")

        run = self.run_with(200, 200, 600, 200, 200, 600)
        for reading in run.led[10:]:
            reading.ms += 7
        self.assertEqual(led_note(run), "LED: 3 blinks, on for about 200, 600, 200 ms.")

    def test_says_when_the_run_timed_out(self):
        run = self.run_with(*[500, 500] * 15, status=runner.TIMEOUT, duration=15.3)
        self.assertEqual(led_note(run), "LED before the timeout: 15 blinks, about 1 second apart.")

    def test_leaves_out_readings_that_cannot_be_trusted(self):
        gap = self.run_with(500, 500)
        gap.led[5:] = [LedReading(r.ms + 101, r.value) for r in gap.led[5:]]
        cases = {
            "not watched": RunResult(runner.OK),
            "a gap that is too long": gap,
            "a problem the harness found": self.run_with(500, led_problem="lost readings"),
            "stopped long before the timeout":
                self.run_with(500, 500, status=runner.TIMEOUT, duration=2.1),
        }
        for name, run in cases.items():
            with self.subTest(name):
                self.assertEqual(led_note(run), "")


if __name__ == "__main__":
    unittest.main()
