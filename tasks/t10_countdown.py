"""Task 10: count down from 5 to 0 on the screen, 1 second apart.

The checker only uses the screen spy's readings. Empty pictures between the numbers are
fine, because a program can erase the screen before each number.
"""

from harness.runner import RunResult
from tasks.base import Task, Verdict, fail
from tasks.screen import describe_pictures, find_pictures, words

NUMBERS = ["5", "4", "3", "2", "1", "0"]
GAP = 1000       # ms from one number to the next
TOLERANCE = 200  # ms, the same as task 1


def check(run: RunResult) -> Verdict:
    readings = [reading for reading in run.screens if reading.texts]
    pictures = find_pictures(readings)
    if [[text.strip() for text in words(p)] for p in pictures] != [[n] for n in NUMBERS]:
        return fail("the screen to count down from 5 to 0, one number at a time",
                    describe_pictures(pictures))
    for first, second in zip(pictures, pictures[1:]):
        gap = second.ms - first.ms
        if abs(gap - GAP) > TOLERANCE:
            return fail("the numbers to be 1 second apart",
                        f"{gap / 1000:.2f} seconds between {words(first)[0].strip()} "
                        f"and {words(second)[0].strip()}")
    return Verdict(True)


TASK = Task(
    id=10,
    name="countdown",
    prompt="Count down from 5 to 0 on the screen. Show one number at a time, 1 second apart.",
    timeout=15,
    check=check,
)
