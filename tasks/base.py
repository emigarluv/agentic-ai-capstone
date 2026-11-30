"""What every task has: a prompt for the model and a checker for the harness."""

from collections.abc import Callable
from dataclasses import dataclass

from harness.runner import RunResult


@dataclass(frozen=True)
class Verdict:
    passed: bool
    message: str = "PASS"  # feedback for the model if the check fails


@dataclass(frozen=True)
class Task:
    id: int
    name: str
    prompt: str     # the model sees this
    timeout: float  # seconds the code may run
    check: Callable[[RunResult], Verdict]  # the model never sees this
    watch_led: bool = False  # run the pin spy, so check() can use run.led


def fail(expected: str, saw: str) -> Verdict:
    """Build the feedback for a failed check.

    The model sees this text, so follow these rules:
    - expected: repeat what the prompt asks for, and nothing more.
    - saw: say what happened, like a sensor would.
    - Never explain how to fix the code or give away anything the model has to
      work out, such as the list of primes, what 1 Hz means, or the SOS pattern.
    """
    return Verdict(False, f"FAIL: expected {expected}, saw {saw}")
