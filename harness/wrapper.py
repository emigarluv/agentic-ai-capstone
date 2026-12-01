"""Prepares the model's code for the board, then sorts out what comes back.

    wrap()    before the run: puts the model's code inside a small program,
              with the pin spy for the LED and the screen spy for the screen
    unwrap()  after the run: separates the spies' readings from the model's output

The model's code runs as its own program, so "line 3" in an error is really line
3 of the model's code. Pasting the spy above it would change the line numbers.
"""

import json
import re
import secrets
from pathlib import Path

from harness import config, runner
from harness.runner import LedReading, OutputLine, RunResult, ScreenReading

BOARD = Path(__file__).resolve().parent.parent / "board"
SPY_CODE = (BOARD / "pin_spy.py").read_text()
SCREEN_SPY_CODE = (BOARD / "screen_spy.py").read_text()
SCREEN_DRIVER = (BOARD / "ssd1306.py").read_text()
TRACEBACK = "Traceback (most recent call last):"

# An invisible character at the start of every spy line. Normal output shouldn't
# include it, so we can still find a spy line if a timeout cuts it off.
MARK = "\x02"


def wrap(code: str, watch_led: bool, watch_screen: bool = False) -> tuple[str, str]:
    """Return the program to send to the board, and the spies' tag for this run.

    The tag is empty if there's no spy. It's random and new for each run, so
    if the model prints "PIN:1", that can't pass for a real reading.
    """
    tag = MARK + secrets.token_hex(4) if watch_led or watch_screen else ""
    # ascii() turns the code into quoted text that keeps every character.
    if watch_led:
        program = SPY_CODE + "\n"
        start = (f"run_with_spy({ascii(code)}, {tag!r}, {config.LED_PIN}, "
                 f"{config.SPY_TIMER}, {config.SPY_EVERY_MS})")
    else:
        program = ""
        start = f'exec({ascii(code)}, {{"__name__": "__main__"}})'
    if watch_screen:
        program += SCREEN_SPY_CODE + "\n"
        start = (f"finish = add_screen({ascii(SCREEN_DRIVER)}, {tag!r})\n"
                 f"try:\n    {start}\nfinally:\n    finish()")
    return f"{program}{start}\n", tag


def unwrap(run: RunResult, tag: str, watch_led: bool = True,
           watch_screen: bool = False) -> None:
    """Clean up a run so it only shows what the model's own code did."""
    if tag:
        led_count, screen_count = _take_out_readings(run, tag)
        if run.status == runner.OK:
            # After a crash or timeout, the attempt fails no matter what the spies saw.
            if watch_led:
                run.led_problem = _find_problem(run.led, led_count)
            if watch_screen and screen_count is None:
                run.screen_problem = "The screen spy didn't finish, so the screen can't be checked."
            elif watch_screen and len(run.screens) != screen_count:
                run.screen_problem = (f"The screen spy sent {screen_count} readings, "
                                      f"but {len(run.screens)} arrived.")
    if run.status == runner.ERROR:
        _remove_wrapper_from_traceback(run)


def _take_out_readings(run: RunResult, tag: str) -> tuple[int | None, int | None]:
    """Move the spies' lines to run.led and run.screens.

    Return the counts the pin spy and the screen spy sent at the end.
    """
    reading = re.compile(rf"{tag} PIN:([01]) (\d+)$")
    screen = re.compile(rf"{tag} SCREEN (\d+) (\[.*\])$")
    end = re.compile(rf"{tag} (END|SCREENS) (\d+)$")
    lines: list[OutputLine] = []
    counts: dict[str, int] = {}
    unfinished = ""  # text the model printed without ending the line

    for line in run.lines:
        text = unfinished + line.text
        if match := reading.search(text):
            # A reading can land in the middle of a line the model is still
            # printing. Keep the model's part and join it to its next text.
            run.led.append(LedReading(ms=int(match[2]), value=int(match[1])))
            unfinished = text[:match.start()]
        elif (match := screen.search(text)) and (texts := _read_texts(match[2])) is not None:
            run.screens.append(ScreenReading(ms=int(match[1]), texts=texts))
            unfinished = text[:match.start()]
        elif match := end.search(text):
            counts[match[1]] = int(match[2])
            if text[:match.start()]:
                lines.append(OutputLine(line.t, text[:match.start()]))
            unfinished = ""
        else:
            lines.append(OutputLine(line.t, text))
            unfinished = ""

    if unfinished:
        lines.append(OutputLine(run.lines[-1].t, unfinished))
    # A timeout can cut off a spy's last line partway through.
    if not counts and lines and MARK in lines[-1].text:
        lines[-1].text = lines[-1].text.split(MARK)[0]
        if not lines[-1].text:
            lines.pop()
    run.lines = lines
    return counts.get("END"), counts.get("SCREENS")


def _read_texts(text: str) -> list | None:
    """Read the screen spy's list, or return None if a timeout cut it off."""
    try:
        return json.loads(text)
    except ValueError:
        return None


def _find_problem(readings: list[LedReading], count: int | None) -> str:
    """Explain why the readings can't be trusted, or return "" if they can."""
    if count is None:
        return "The pin spy didn't finish, so the LED can't be checked."
    if len(readings) != count:
        return f"The pin spy sent {count} readings, but {len(readings)} arrived."
    return find_gap(readings)


def find_gap(readings: list[LedReading]) -> str:
    """Describe the first gap that is too long, or return "" if there isn't one."""
    for first, second in zip(readings, readings[1:]):
        gap = second.ms - first.ms
        if not 0 <= gap <= config.SPY_MAX_GAP_MS:
            return (f"The pin spy had a {gap} ms gap between readings at {first.ms} ms. "
                    f"The limit is {config.SPY_MAX_GAP_MS} ms.")
    return ""


def _remove_wrapper_from_traceback(run: RunResult) -> None:
    """Leave out the harness's own lines, which would confuse the model.

    MicroPython calls the harness's code "<stdin>" and the model's "<string>".
    """
    def from_wrapper(text: str) -> bool:
        return text.startswith('  File "<stdin>"')

    run.error = "\n".join(text for text in run.error.split("\n") if not from_wrapper(text))
    start = max((i for i, line in enumerate(run.lines) if TRACEBACK in line.text),
                default=len(run.lines))
    run.lines = run.lines[:start] + [line for line in run.lines[start:]
                                     if not from_wrapper(line.text)]
