"""Step 1 check: can the runner handle good, crashing, and stuck programs?

This needs the real board. From the project folder, run:
    esp-venv/bin/python -m tests.check_runner
"""

import sys
import time
from pathlib import Path

from harness import config, runner

PROGRAMS = Path(__file__).parent / "programs"
UPTIME_CODE = "import time\nprint(time.ticks_ms())"

failures = 0


def check(name, passed, details=""):
    global failures
    print(f"  {'PASS' if passed else 'FAIL'}: {name}" + (f" ({details})" if details else ""))
    if not passed:
        failures += 1


def run_program(name, timeout):
    print(f"\n=== {name} (time limit: {timeout} s) ===")
    result = runner.run_code((PROGRAMS / name).read_text(), timeout)
    print(f"  status={result.status}  duration={result.duration:.2f} s  recovery={result.recovery}")
    for line in result.lines:
        print(f"  [{line.t:5.2f} s] {line.text}")
    if result.status == runner.HARNESS_ERROR:
        print(f"  harness problem: {result.error}")
    if not result.board_ready:
        print(f"\nSTOPPED: the board on {config.PORT} isn't answering.")
        print("Check the USB cable, close other programs using the port, "
              "press EN on the board, then try again.")
        sys.exit(1)
    return result


def check_next_run_works():
    result = runner.run_code("print('alive')", timeout=5)
    works = result.status == runner.OK and [line.text for line in result.lines] == ["alive"]
    check("the next program runs normally", works, result.error)


def read_uptime_ms():
    """Milliseconds since the chip started, or None if the board didn't answer."""
    result = runner.run_code(UPTIME_CODE, timeout=5)
    if result.status == runner.OK and len(result.lines) == 1:
        return int(result.lines[0].text)
    print(f"  could not read uptime: {result.status} {result.error}")
    return None


def main():
    print(f"Port: {config.PORT}. This takes about 1 to 2 minutes.")

    result = run_program("normal.py", timeout=5)
    check("status is ok", result.status == runner.OK)
    texts = [line.text for line in result.lines]
    check("both lines arrived", texts == ["start", "end"])
    if len(result.lines) == 2:
        gap = result.lines[1].t - result.lines[0].t
        check("the lines are about 1 s apart", 0.8 <= gap <= 1.2, f"{gap:.2f} s")
    check_next_run_works()

    result = run_program("crash.py", timeout=5)
    check("status is error", result.status == runner.ERROR)
    check("the output before the crash is kept",
          bool(result.lines) and result.lines[0].text == "before crash")
    check("the error names the cause and line 3",
          "ZeroDivisionError" in result.error and "line 3" in result.error)
    check_next_run_works()

    result = run_program("infinite.py", timeout=4)
    check("status is timeout", result.status == runner.TIMEOUT)
    check("it stopped at about 4 s", 3.9 <= result.duration <= 5, f"{result.duration:.2f} s")
    check("the output before the timeout is kept", len(result.lines) >= 5)
    check_next_run_works()

    result = run_program("stubborn.py", timeout=4)
    check("status is timeout", result.status == runner.TIMEOUT)
    check("the program started", [line.text for line in result.lines] == ["ignoring Ctrl-C"])
    check("it needed the USB restart", result.recovery == runner.HARD_RESET, result.recovery)
    check_next_run_works()

    # ticks_ms() should keep counting through a soft reset, but a real restart
    # sets it back to 0. The wait keeps "before" larger than a fresh start.
    print("\n=== USB restart ===")
    print("  waiting 10 s so the uptime before the restart is clearly larger...")
    time.sleep(10)
    before = read_uptime_ms()
    check("the restart signal was sent", runner.hard_reset())
    after = read_uptime_ms()
    check("the chip really restarted",
          before is not None and after is not None and after < before,
          f"uptime before: {before} ms, after: {after} ms")

    print(f"\n{'ALL CHECKS PASSED' if failures == 0 else f'{failures} CHECK(S) FAILED'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
