"""Checks the task checkers on the real board, without using the model.

Every good program in tests/solutions must pass its checker, and every bad one
must fail it. From the project folder, run:
    esp-venv/bin/python -m tests.check_tasks
    esp-venv/bin/python -m tests.check_tasks 1    (only task 1)
"""

import sys
from pathlib import Path

from harness.loop import HARNESS_ERROR, PASS, WRONG_BEHAVIOR, judge, run_safely
from tasks import TASKS
from tasks.led import draw

SOLUTIONS = Path(__file__).parent / "solutions"


def main() -> int:
    numbers = [int(n) for n in sys.argv[1:]] or sorted(TASKS)
    failures = 0
    for number in numbers:
        task = TASKS[number]
        programs = sorted((SOLUTIONS / f"task{number:02d}").glob("*.py"))
        kinds = {program.name.split("_")[0].removesuffix(".py") for program in programs}
        print(f"\n=== Task {number}: {task.prompt} ===")
        if kinds != {"good", "bad"}:
            print("  FAIL: this task needs at least one good and one bad program")
            failures += 1

        for program in programs:
            # A bad program must run and then fail the checker. If it crashes or is
            # blocked, it never reaches the checker, so it doesn't test it.
            expected = PASS if program.name.startswith("good") else WRONG_BEHAVIOR
            checked, run = run_safely(program.read_text(), task.timeout,
                                      task.watch_led)
            outcome, message = judge(task, checked, run)
            ok = outcome == expected and not run.error if run else False
            failures += not ok
            print(f"  {'PASS' if ok else 'FAIL'}: {program.name} gave {outcome}, expected {expected}")
            print(f"        checker said: {message}")
            if run and run.led:
                print(f"        LED: {draw(run.led)}")
            if outcome == HARNESS_ERROR or (run and not run.board_ready):
                print("\nSTOPPED: check the USB cable, press EN on the board, then try again.")
                return 1

    print(f"\n{'ALL CHECKS PASSED' if failures == 0 else f'{failures} CHECK(S) FAILED'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
