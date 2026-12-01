"""Screen spy tests. The real spy and driver run here on a simulated board and screen."""

import contextlib
import io
import itertools
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from harness import runner, wrapper
from harness.runner import OutputLine, RunResult, ScreenReading
from tests import check_screen_spy as board_check

TAG = wrapper.MARK + "3f9a1c0e"


class FrameBuffer:
    """A small copy of MicroPython's FrameBuffer. Its letters are made-up patterns."""

    def __init__(self, buffer, width, height, _format):
        self._buffer, self._width, self._height = buffer, width, height

    def pixel(self, x, y, color=None):
        if not (0 <= x < self._width and 0 <= y < self._height):
            return 0
        place, bit = (y // 8) * self._width + x, 1 << (y % 8)
        if color is None:
            return int(bool(self._buffer[place] & bit))
        self._buffer[place] = self._buffer[place] & ~bit | (bit if color else 0)

    def fill_rect(self, x, y, width, height, color):
        for px, py in itertools.product(range(x, x + width), range(y, y + height)):
            self.pixel(px, py, color)

    def fill(self, color):
        self.fill_rect(0, 0, self._width, self._height, color)

    def text(self, text, x, y, color=1):
        for i, c in enumerate(text):
            for px, py in itertools.product(range(8), range(8)):
                if c != " " and (ord(c) * (px + 3) >> py) & 1:
                    self.pixel(x + 8 * i + px, y + py, color)

    def blit(self, source, x, y):
        for px, py in itertools.product(range(source._width), range(source._height)):
            self.pixel(x + px, y + py, source.pixel(px, py))


class FakeScreen:
    """A pretend board and screen. It saves each picture the driver sends."""

    def __init__(self, connected=True):
        self.connected, self.now, self.pictures = connected, 0, []

    def run(self, program):
        fake = self

        class I2C:
            def __init__(self, *args, **kwargs):
                pass

            def writeto(self, address, data):
                if not fake.connected:
                    raise OSError(19)

            def writevto(self, address, parts):
                fake.pictures.append(bytes(parts[1]))

        class Pin:
            def __init__(self, number, *args):
                self.number = number

            def value(self):
                return 0

        class Timer:
            PERIODIC = 1

            def __init__(self, number):
                pass

            def init(self, **options):
                pass

            def deinit(self):
                pass

        def sleep(seconds):
            fake.now += int(seconds * 1000)

        modules = {
            "machine": dict(I2C=I2C, Pin=Pin, Timer=Timer),
            "framebuf": dict(FrameBuffer=FrameBuffer, MONO_VLSB=0),
            "micropython": dict(const=lambda value: value),
            "gc": dict(collect=lambda: None, mem_free=lambda: 1000),
            "time": dict(sleep=sleep, ticks_ms=lambda: fake.now,
                         ticks_diff=lambda a, b: a - b),
        }
        modules = {name: types.SimpleNamespace(**parts) for name, parts in modules.items()}
        output, status, error = io.StringIO(), runner.OK, ""
        with patch.dict(sys.modules, modules), contextlib.redirect_stdout(output):
            try:
                exec(compile(program, "<stdin>", "exec"), {})
            except Exception as e:
                status, error = runner.ERROR, repr(e)
        return RunResult(status, [OutputLine(0, text) for text in output.getvalue().splitlines()],
                         error=error, duration=1, recovery=runner.SOFT_RESET)


def run_code(code, watch_led=False, **options):
    screen = FakeScreen(**options)
    program, tag = wrapper.wrap(code, watch_led, watch_screen=True)
    run = screen.run(program)
    wrapper.unwrap(run, tag, watch_led, watch_screen=True)
    return run, screen


def make_run(*lines, status=runner.OK):
    run = RunResult(status, [OutputLine(0, text) for text in lines])
    wrapper.unwrap(run, TAG, watch_led=False, watch_screen=True)
    return run


class ScreenSpyTest(unittest.TestCase):
    def test_the_board_check_passes_on_a_simulated_screen(self):
        # This runs every program in tests/programs/screen with its expected results.
        with patch.object(board_check, "failures", 0), \
                patch.object(runner, "run_code", lambda program, timeout: FakeScreen().run(program)), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            code = board_check.main()
        self.assertEqual(code, 0, output.getvalue())

    def test_the_real_driver_sends_the_picture(self):
        run, screen = run_code((board_check.PROGRAMS / "hello.py").read_text())
        blank, hello = screen.pictures
        self.assertEqual((len(hello), any(blank), any(hello)), (1024, False, True))
        self.assertEqual(len(run.screens), 2)

    def test_nothing_is_reported_if_the_screen_does_not_answer(self):
        run, _ = run_code((board_check.PROGRAMS / "hello.py").read_text(), connected=False)
        self.assertEqual((run.status, run.screens, run.lines), (runner.ERROR, [], []))
        self.assertIn("OSError", run.error)

    def test_the_spy_is_not_sent_unless_needed(self):
        for watch_led in (True, False):
            self.assertNotIn("ssd1306", wrapper.wrap("pass", watch_led)[0])

    def test_missing_readings_are_never_trusted(self):
        line = f'{TAG} SCREEN 5 [["HI", 0, 0]]'
        self.assertIn("didn't finish", make_run(line).screen_problem)
        self.assertIn("sent 2 readings, but 1 arrived",
                      make_run(line, f"{TAG} SCREENS 2").screen_problem)
        run = make_run("a" + line, "b", f"{TAG} SCREENS 1")
        self.assertEqual((run.screen_problem, run.screens, [text.text for text in run.lines]),
                         ("", [ScreenReading(5, [["HI", 0, 0]])], ["ab"]))

    def test_a_timeout_can_cut_off_the_last_reading(self):
        line = f'{TAG} SCREEN 5 [["HI]]", 0, 0]]'
        for end in range(1, len(line)):
            run = make_run("hi", line[:end], status=runner.TIMEOUT)
            self.assertEqual((run.screens, [text.text for text in run.lines]), ([], ["hi"]))


if __name__ == "__main__":
    unittest.main()
