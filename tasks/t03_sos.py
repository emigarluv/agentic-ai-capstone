"""Task 3: blink SOS in Morse code.

Morse code spells letters with short and long signals. The model has to know
the pattern for SOS. The checker only uses the pin spy's readings.

The feedback must never include the SOS pattern or the number of blinks, because
that would give away the answer. It can repeat the timing rules in the prompt
and describe what the LED did.
"""

from harness.runner import RunResult
from tasks.base import Task, Verdict, fail
from tasks.led import Blink, find_blinks

SOS = ["short"] * 3 + ["long"] * 3 + ["short"] * 3
LENGTHS = {"short": 200, "long": 600}  # ms
MIN_GAP = 200    # ms off between blinks. Longer gaps between letters are fine.
TOLERANCE = 100  # ms. The readings alone can be off by about 50 ms.
MAX_SHOWN = 12   # blinks to describe in the feedback


def check(run: RunResult) -> Verdict:
    blinks = find_blinks(run.led)
    if not blinks:
        return fail("SOS in Morse code", "no blinks (the LED never turned on)")

    kinds = [_kind(blink) for blink in blinks]
    if None in kinds:
        number = kinds.index(None)
        return fail("every blink to last about 200 ms (short) or 600 ms (long)",
                    f"blink {number + 1} last about {blinks[number].length} ms")

    for number, (first, second) in enumerate(zip(blinks, blinks[1:]), start=1):
        gap = second.start - first.end
        if gap < MIN_GAP - TOLERANCE:
            return fail("the LED to be off for at least 200 ms between blinks",
                        f"about {gap} ms off after blink {number}")

    if kinds != SOS:
        more = ", ..." if len(kinds) > MAX_SHOWN else ""
        return fail("SOS in Morse code", f"{', '.join(kinds[:MAX_SHOWN])}{more}")
    return Verdict(True)


def _kind(blink: Blink) -> str | None:
    """Return "short" or "long", or None if the length doesn't match either."""
    for kind, length in LENGTHS.items():
        if abs(blink.length - length) <= TOLERANCE:
            return kind
    return None


TASK = Task(
    id=3,
    name="sos",
    prompt="Blink SOS in Morse code on the LED one time. "
           "Use 200 ms for a short blink and 600 ms for a long blink. "
           "Keep the LED off for at least 200 ms between blinks.",
    timeout=15,  # a correct SOS takes about 5 seconds
    check=check,
    watch_led=True,
)
