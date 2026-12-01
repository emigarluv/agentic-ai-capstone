"""Prepares the model's code for the board, then sorts out what comes back.

    wrap()    before the run: puts the model's code inside a small program,
              with the pin spy if the task uses the LED
    unwrap()  after the run: separates the spy's readings from the model's output

The model's code runs as its own program, so "line 3" in an error is really line
3 of the model's code. Pasting the spy above it would change the line numbers.
"""

import re
import secrets
from pathlib import Path

from harness import config, runner
from harness.runner import LedReading, OutputLine, RunResult

SPY_CODE = (Path(__file__).resolve().parent.parent / "board" / "pin_spy.py").read_text()
TRACEBACK = "Traceback (most recent call last):"

# An invisible character at the start of every spy line. Normal output shouldn't
# include it, so we can still find a spy line if a timeout cuts it off.
MARK = "\x02"


def wrap(code: str, watch_led: bool) -> tuple[str, str]:
    """Return the program to send to the board, and the spy's tag for this run.

    The tag is empty if the spy isn't used. It's random and new for each run, so
    if the model prints "PIN:1", that can't pass for a real reading.
    """
    # ascii() turns the code into quoted text that keeps every character.
    if not watch_led:
        return f'exec({ascii(code)}, {{"__name__": "__main__"}})\n', ""
    tag = MARK + secrets.token_hex(4)
    return (f"{SPY_CODE}\n"
            f"run_with_spy({ascii(code)}, {tag!r}, {config.LED_PIN}, "
            f"{config.SPY_TIMER}, {config.SPY_EVERY_MS})\n"), tag


def unwrap(run: RunResult, tag: str) -> None:
    """Clean up a run so it only shows what the model's own code did."""
    if tag:
        count = _take_out_readings(run, tag)
        if run.status == runner.OK:
            # After a crash or timeout, the attempt fails no matter what the LED did.
            run.led_problem = _find_problem(run.led, count)
    if run.status == runner.ERROR:
        _remove_wrapper_from_traceback(run)


def _take_out_readings(run: RunResult, tag: str) -> int | None:
    """Move the spy's lines from run.lines to run.led. Return the count from END."""
    reading = re.compile(rf"{tag} PIN:([01]) (\d+)$")
    end = re.compile(rf"{tag} END (\d+)$")
    lines: list[OutputLine] = []
    count = None
    unfinished = ""  # text the model printed without ending the line

    for line in run.lines:
        text = unfinished + line.text
        if match := reading.search(text):
            # A reading can land in the middle of a line the model is still
            # printing. Keep the model's part and join it to its next text.
            run.led.append(LedReading(ms=int(match[2]), value=int(match[1])))
            unfinished = text[:match.start()]
        elif match := end.search(text):
            count = int(match[1])
            if text[:match.start()]:
                lines.append(OutputLine(line.t, text[:match.start()]))
            unfinished = ""
        else:
            lines.append(OutputLine(line.t, text))
            unfinished = ""

    if unfinished:
        lines.append(OutputLine(run.lines[-1].t, unfinished))
    # A timeout can cut off the spy's last line partway through.
    if count is None and lines and MARK in lines[-1].text:
        lines[-1].text = lines[-1].text.split(MARK)[0]
        if not lines[-1].text:
            lines.pop()
    run.lines = lines
    return count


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
