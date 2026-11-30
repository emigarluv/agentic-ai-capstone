"""Task 4: print the prime numbers below 100.

A prime is a whole number above 1 that can only be divided evenly by 1 and
itself. The prompt says how to print the numbers, so a correct program can't
fail because it chose a different layout.

The feedback repeats the goal and shows what the program printed. It never says
which numbers are wrong or missing, or how many primes there are, because the
model has to work that out.
"""

from harness.runner import RunResult
from tasks.base import Task, Verdict, fail

GOAL = "the prime numbers below 100, one per line and nothing else"
PRIMES = [n for n in range(2, 100) if all(n % d for d in range(2, n))]
MAX_SHOWN = 30   # lines of the program's output to show in the feedback
MAX_LENGTH = 40  # characters to show from each line


def check(run: RunResult) -> Verdict:
    # Blank lines don't count. Every other line must be just the next prime.
    lines = [line.text.strip() for line in run.lines if line.text.strip()]
    if lines == [str(prime) for prime in PRIMES]:
        return Verdict(True)
    if not lines:
        return fail(GOAL, "no output")

    shown = ", ".join(repr(_shorten(line)) for line in lines[:MAX_SHOWN])
    more = ", ..." if len(lines) > MAX_SHOWN else ""
    return fail(GOAL, f"{len(lines)} line(s): {shown}{more}")


def _shorten(line: str) -> str:
    return line if len(line) <= MAX_LENGTH else line[:MAX_LENGTH] + "..."


TASK = Task(
    id=4,
    name="primes",
    prompt="Print the prime numbers below 100, one per line. Print nothing else.",
    timeout=10,
    check=check,
)
