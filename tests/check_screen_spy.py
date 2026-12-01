"""Step 8 check: do the screen driver and screen spy work from RAM?

This needs the real board and screen, but not the model. It only runs our own test
programs. Nothing is saved on the board. From the project folder, run:
    esp-venv/bin/python -m tests.check_screen_spy

The spy can't see the screen. When the test ends, check that HELLO is on the screen.
"""

import sys
from pathlib import Path

from harness import config, runner, wrapper

PROGRAMS = Path(__file__).parent / "programs" / "screen"
HELLO_RUNS = 5
HELLO = [["HELLO", 44, 28]]
ONE_TWO, DARK = [["ONE", 0, 0], ["TWO", 0, 16]], [["DARK", 8, 8]]

failures = 0


def check(name, passed, details=""):
    global failures
    print(f"  {'PASS' if passed else 'FAIL'}: {name}" + (f" ({details})" if details else ""))
    failures += not passed


def run_program(name, watch_led=False):
    print(f"\n=== {name}{' with both spies' if watch_led else ''} ===")
    program, tag = wrapper.wrap((PROGRAMS / name).read_text(), watch_led, watch_screen=True)
    run = runner.run_code(program, timeout=10)
    wrapper.unwrap(run, tag, watch_led, watch_screen=True)
    if run.status == runner.HARNESS_ERROR or not run.board_ready:
        print(f"\nSTOPPED: the board on {config.PORT} isn't answering. {run.error}\n"
              "Close other programs that use the board, press EN, and try again. "
              "Unplug USB before you touch any wires.")
        sys.exit(2)
    check("the program finished", run.status == runner.OK, run.error)
    check("every reading arrived", not run.screen_problem and not run.led_problem,
          run.screen_problem or run.led_problem)
    print(f"  Took {run.duration:.1f} s")
    return run, [reading.texts for reading in run.screens], [line.text for line in run.lines]


def main() -> int:
    print(f"Port: {config.PORT}. This takes about 1 minute.")

    _, screens, texts = run_program("hidden.py")
    check("hidden text isn't reported", screens == [[]] * 6, f"saw {screens}")
    check("a fake reading stays in the normal output",
          texts == ['SCREEN 0 [["HELLO", 0, 0]]'], f"saw {texts}")

    run, screens, _ = run_program("changes.py")
    check("every change is reported", screens == [[], ONE_TWO, DARK, [], DARK],
          f"saw {screens}")
    gap = run.screens[2].ms - run.screens[1].ms if len(run.screens) > 2 else None
    check("the pictures are about 1 second apart", gap is not None and 950 <= gap <= 1250,
          f"{gap} ms")

    # The last run also uses the pin spy. HELLO stays on the screen after the reset.
    for number in range(1, HELLO_RUNS + 1):
        _, screens, texts = run_program("hello.py", watch_led=number == HELLO_RUNS)
        check(f"HELLO was sent to the screen (run {number} of {HELLO_RUNS})",
              screens == [[], HELLO], f"saw {screens}")
        print("  " + "\n  ".join(texts))

    print(f"\n{'ALL CHECKS PASSED' if failures == 0 else f'{failures} CHECK(S) FAILED'}")
    print("Now look at the screen. HELLO should be near the middle.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
