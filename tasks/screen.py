"""Helpers for tasks that use the screen. The screen spy records what it should show."""

from harness import runner
from harness.runner import RunResult, ScreenReading

MAX_PICTURES = 12  # in a note for the model


def find_pictures(readings: list[ScreenReading]) -> list[ScreenReading]:
    """Return each picture once, even if the same one is sent again right away.

    The driver always starts with an empty picture, so leave that one out.
    """
    pictures: list[ScreenReading] = []
    for reading in readings:
        before = pictures[-1].texts if pictures else []
        if reading.texts != before:
            pictures.append(reading)
    return pictures


def words(picture: ScreenReading) -> list[str]:
    """Return the text in a picture, from top to bottom and left to right."""
    return [text for text, x, y in sorted(picture.texts, key=lambda item: (item[2], item[1]))]


def describe_pictures(pictures: list[ScreenReading]) -> str:
    shown = [", ".join(f'"{text}"' for text in words(picture)) or "no text"
             for picture in pictures[:MAX_PICTURES]]
    more = ", ..." if len(pictures) > MAX_PICTURES else ""
    return (", then ".join(shown) or "no text") + more


def screen_note(run: RunResult) -> str:
    """Say what text the screen showed. Return "" if it wasn't used or can't be trusted."""
    if not run.screens or run.screen_problem:
        return ""
    when = " before the timeout" if run.status == runner.TIMEOUT else ""
    return f"Screen{when}: {describe_pictures(find_pictures(run.screens))}."
