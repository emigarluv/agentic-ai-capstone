"""Task 9: blink the LED while counting from 1 to 10.

The program must print each number and blink the LED once for each one. The checker uses
the printed output for the numbers and the pin spy for the LED.
"""

from harness.runner import RunResult
from tasks.base import Task, Verdict, fail
from tasks.led import find_blinks

COUNT = 10
PERIOD = 1000    # ms from the start of one blink to the start of the next
TOLERANCE = 150  # ms, the same as task 2


def check(run: RunResult) -> Verdict:
    texts = [line.text.strip() for line in run.lines if line.text.strip()]
    if texts != [str(number) for number in range(1, COUNT + 1)]:
        shown = ", ".join(repr(text) for text in texts[:COUNT + 1]) or "no output"
        return fail(f"the numbers 1 to {COUNT}, one per line",
                    f"{len(texts)} line(s): {shown}")

    blinks = find_blinks(run.led)
    if len(blinks) != COUNT:
        return fail("one LED blink for each number", f"{len(blinks)} blink(s)")
    for number, (first, second) in enumerate(zip(blinks, blinks[1:]), start=1):
        gap = second.start - first.start
        if abs(gap - PERIOD) > TOLERANCE:
            return fail("the blinks to start 1 second apart",
                        f"{gap / 1000:.2f} seconds between blinks {number} and {number + 1}")
    return Verdict(True)


TASK = Task(
    id=9,
    name="count_blink",
    prompt="Count from 1 to 10. Print each number on its own line and blink the LED once "
           "for each number. Start the blinks 1 second apart.",
    timeout=15,
    check=check,
    watch_led=True,
)
