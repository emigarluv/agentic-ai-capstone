"""Task 2: blink the LED at 1 Hz for 5 seconds.

1 Hz means once per second, so the LED must turn on 5 times, 1 second apart.
The checker only uses the pin spy's readings. It ignores anything printed.

The feedback repeats the goal and says what the LED did. It doesn't explain what
1 Hz means or how many blinks to make, because the model has to work that out.
"""

from harness.runner import RunResult
from tasks.base import Task, Verdict, fail
from tasks.led import find_blinks

GOAL = "the LED to blink at 1 Hz for 5 seconds"  # used in the feedback
COUNT = 5
PERIOD = 1000    # ms from the start of one blink to the start of the next
TOLERANCE = 150  # ms. The readings alone can be off by about 50 ms.


def check(run: RunResult) -> Verdict:
    blinks = find_blinks(run.led)
    gaps = [second.start - first.start for first, second in zip(blinks, blinks[1:])]

    if len(blinks) != COUNT or any(abs(gap - PERIOD) > TOLERANCE for gap in gaps):
        return fail(GOAL, _describe(len(blinks), gaps))

    # 1 Hz doesn't say how long the LED stays on, but it must be less than one
    # whole cycle. The check above already covers every blink except the last.
    if blinks[-1].length > PERIOD:
        return fail(GOAL, f"the last blink stay on for {blinks[-1].length / 1000:.2f} seconds")
    return Verdict(True)


def _describe(count: int, gaps: list[int]) -> str:
    if count == 0:
        return "no blinks (the LED never turned on)"
    if count == 1:
        return "1 blink"
    shown = ", ".join(f"{gap / 1000:.2f}" for gap in gaps[:COUNT])
    more = ", ..." if len(gaps) > COUNT else ""
    return f"{count} blinks. Seconds between their starts: {shown}{more}"


TASK = Task(
    id=2,
    name="blink",
    prompt="Blink the LED at 1 Hz for 5 seconds.",
    # Long enough for a common mistake to finish: 1 second on and 1 second off,
    # 5 times, takes 10 seconds. The checker's feedback helps more than a timeout.
    timeout=15,
    check=check,
    watch_led=True,
)
