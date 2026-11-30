"""Turns the pin spy's readings into LED blinks, for the LED task checkers."""

from dataclasses import dataclass

from harness.runner import LedReading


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
