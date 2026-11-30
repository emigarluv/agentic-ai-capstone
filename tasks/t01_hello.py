"""Task 1: print "hello" 5 times, 1 second apart."""

from harness.runner import RunResult
from tasks.base import Task, Verdict, fail

COUNT = 5
GAP = 1.0        # seconds between lines
TOLERANCE = 0.2  # how far from GAP is still fine (USB adds a small delay)


def check(run: RunResult) -> Verdict:
    # Blank lines don't count. Anything else must be exactly "hello".
    lines = [line for line in run.lines if line.text.strip()]
    texts = [line.text.strip() for line in lines]

    if texts != ["hello"] * COUNT:
        shown = ", ".join(repr(text) for text in texts[:COUNT + 1]) or "no output"
        return fail(f"exactly {COUNT} lines, each saying hello",
                    f"{len(texts)} line(s): {shown}")

    for number, (first, second) in enumerate(zip(lines, lines[1:]), start=1):
        gap = second.t - first.t
        if abs(gap - GAP) > TOLERANCE:
            return fail(f"about {GAP:.0f} second between lines",
                        f"{gap:.2f} seconds between lines {number} and {number + 1}")
    return Verdict(True)


TASK = Task(
    id=1,
    name="hello",
    prompt='Print "hello" 5 times, 1 second apart.',
    timeout=10,
    check=check,
)
