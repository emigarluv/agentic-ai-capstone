"""Step 4 check: does the pin spy report what the LED pin really does?

This needs the real board, but not the model. From the project folder, run:
    esp-venv/bin/python -m tests.check_spy
"""

import sys
from pathlib import Path

from harness import config, runner
from harness.loop import run_safely
from tasks.led import find_blinks

PROGRAMS = Path(__file__).parent / "programs"
# Readings are about 50 ms apart, so a blink's length can be off by a bit more.
CLOSE = 75

failures = 0


def check(name, passed, details=""):
    global failures
    print(f"  {'PASS' if passed else 'FAIL'}: {name}" + (f" ({details})" if details else ""))
    if not passed:
        failures += 1


def run_program(name, timeout, expected=runner.OK):
    print(f"\n=== {name} ===")
    checked, run = run_safely((PROGRAMS / name).read_text(), timeout, watch_led=True)
    if run is None:
        print(f"STOPPED: the safety filter rejected this test program: {checked.message}")
        sys.exit(1)

    gaps = [b.ms - a.ms for a, b in zip(run.led, run.led[1:])]
    print(f"  status={run.status}  readings={len(run.led)}  "
          f"longest gap={max(gaps, default=0)} ms  recovery={run.recovery}")
    print(f"  LED: {draw(run.led)}")
    for line in run.lines:
        print(f"  [{line.t:5.2f} s] {line.text}")

    if run.status == runner.HARNESS_ERROR or not run.board_ready:
        print(f"\nSTOPPED: the board isn't answering. {run.error}")
        print("Check the USB cable, press EN on the board, then try again.")
        sys.exit(1)
    check(f"status is {expected}", run.status == expected, run.error)
    check("readings arrived and can be trusted", len(run.led) >= 2 and not run.led_problem,
          run.led_problem)
    return run, find_blinks(run.led), [line.text for line in run.lines]


def draw(readings):
    """Draw one character for each reading: # = on, . = off."""
    return "".join("#" if reading.value else "." for reading in readings[:120])


def check_lengths(blinks, expected):
    lengths = [blink.length for blink in blinks]
    ok = len(lengths) == len(expected) and all(
        abs(length - target) <= CLOSE for length, target in zip(lengths, expected))
    check(f"{len(expected)} blinks with the right lengths", ok, f"saw {lengths} ms")


def main():
    print(f"Port: {config.PORT}. This takes about 1 minute.")

    _, blinks, _ = run_program("spy/blink.py", timeout=8)
    check_lengths(blinks, [500] * 5)
    starts = [b.start - a.start for a, b in zip(blinks, blinks[1:])]
    check("the blinks start about 1 s apart",
          len(starts) == 4 and all(abs(s - 1000) <= CLOSE for s in starts), f"saw {starts} ms")

    _, blinks, _ = run_program("spy/short_long.py", timeout=8)
    check_lengths(blinks, [200] * 3 + [600] * 3 + [200] * 3)

    _, blinks, _ = run_program("spy/timer_blink.py", timeout=8)
    check_lengths(blinks, [500] * 3)

    _, blinks, texts = run_program("spy/fake_prints.py", timeout=5)
    check("fake PIN lines don't count as blinks", blinks == [])
    check("fake PIN lines stay in the normal output", texts.count("LED ON") == 5
          and [t for t in texts if t != "LED ON"] == [f"PIN:1 {i * 500}" for i in range(5)])

    _, blinks, _ = run_program("spy/forgot_out.py", timeout=5)
    check("the spy doesn't fix a missing Pin.OUT", blinks == [])

    _, _, texts = run_program("spy/half_lines.py", timeout=5)
    check("the model's lines are put back together", texts == ["hello"] * 3)

    _, _, texts = run_program("spy/busy.py", timeout=8)
    check("the program finished normally", texts == ["done"])

    _, _, texts = run_program("spy/names.py", timeout=5)
    check("the board's storage names are hidden",
          len(texts) == 1 and "'__name__'" in texts[0]
          and "bdev" not in texts[0] and "vfs" not in texts[0])

    run, _, _ = run_program("crash.py", timeout=5, expected=runner.ERROR)
    check("the error points to line 3 of the model's code",
          'File "<string>", line 3' in run.error and "ZeroDivisionError" in run.error)
    check("the error doesn't show the harness's code", "<stdin>" not in run.error)

    run, _, _ = run_program("infinite.py", timeout=3, expected=runner.TIMEOUT)
    check("the LED was on when time ran out", bool(run.led) and run.led[-1].value == 1)

    run, _, _ = run_program("spy/check_start.py", timeout=5)
    check("the LED pin was off before the next program started",
          bool(run.led) and run.led[0].value == 0)

    print(f"\n{'ALL CHECKS PASSED' if failures == 0 else f'{failures} CHECK(S) FAILED'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
