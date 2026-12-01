"""Turns the pin spy's readings into blinks for the checkers and notes for the model."""

from dataclasses import dataclass

from harness import config
from harness.runner import TIMEOUT, LedReading, RunResult
from harness.wrapper import find_gap

EVEN = 100      # ms. Starts this close to evenly spaced count as even.
MAX_SHOWN = 12  # blinks to list in a note


@dataclass(frozen=True)
class Blink:
    """One time the LED was on. Readings are about 50 ms apart, so the start and
    end can each be off by about that much."""
    start: int  # ms after the program started
    end: int

    @property
    def length(self) -> int:
        return self.end - self.start


def find_blinks(readings: list[LedReading]) -> list[Blink]:
    """Find each time the LED turned on and back off.

    If the LED is still on at the end, the last blink ends at the last reading.
    """
    blinks = []
    start = None
    for reading in readings:
        if reading.value and start is None:
            start = reading.ms
        elif not reading.value and start is not None:
            blinks.append(Blink(start, reading.ms))
            start = None
    if start is not None:
        blinks.append(Blink(start, readings[-1].ms))
    return blinks


def draw(readings: list[LedReading]) -> str:
    """Draw one character for each reading: # = on, . = off."""
    return "".join("#" if reading.value else "." for reading in readings)


def led_note(run: RunResult) -> str:
    """Tell the model what the LED did, but not how to fix the code.

    Return "" if the LED wasn't watched or its readings can't be trusted.
    """
    if len(run.led) < 2 or run.led_problem or find_gap(run.led):
        return ""
    if run.status != TIMEOUT:
        return f"LED: {_describe(find_blinks(run.led))}."
    # If the readings stopped early, we don't know what the LED did after that.
    if run.duration * 1000 - run.led[-1].ms > config.SPY_MAX_END_GAP_MS:
        return ""
    return f"LED before the timeout: {_describe(find_blinks(run.led))}."


def _describe(blinks: list[Blink]) -> str:
    if not blinks:
        return "no blinks (it never turned on)"
    if len(blinks) == 1:
        return f"1 blink, on for about {_seconds(blinks[0].length)}"

    gaps = [second.start - first.start for first, second in zip(blinks, blinks[1:])]
    if max(gaps) - min(gaps) <= EVEN:
        return f"{len(blinks)} blinks, about {_seconds(sum(gaps) / len(gaps))} apart"
    lengths = ", ".join(str(_round(blink.length)) for blink in blinks[:MAX_SHOWN])
    more = ", ..." if len(blinks) > MAX_SHOWN else ""
    return f"{len(blinks)} blinks, on for about {lengths}{more} ms"


def _round(ms: float) -> int:
    """Round to the time between readings. They can't be more exact than that."""
    return round(ms / config.SPY_EVERY_MS) * config.SPY_EVERY_MS


def _seconds(ms: float) -> str:
    number = f"{_round(ms) / 1000:.2f}".rstrip("0").rstrip(".")
    return f"{number} second" if number == "1" else f"{number} seconds"
