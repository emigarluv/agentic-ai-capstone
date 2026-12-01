"""A screen check for a person, because the screen spy can't see the real screen.

This needs the real board and screen, but not the model. Nothing is saved on the board.
Don't run it during another board run. From the project folder, run:
    esp-venv/bin/python -m tests.check_screen_by_eye

It shows three things. After each one, type y if the screen matches or n if it doesn't.
"""

import sys
from pathlib import Path

from harness import config, runner
from harness.loop import HARNESS_ERROR, PASS, judge, run_safely
from harness.status import PROGRAM, SCREEN_DRIVER
from tasks import TASKS

SOLUTIONS = Path(__file__).parent / "solutions"
STATUS = ["Task 8  Setup D", "Submissions: 1/5", "Latest result:", "pass", "PASSED"]


def run_task(number: int) -> None:
    """Run a correct program through the safety filter, the spy, and the checker."""
    task = TASKS[number]
    code = (SOLUTIONS / f"task{number:02d}" / "good.py").read_text()
    checked, run = run_safely(code, task.timeout, task.watch_led)
    outcome, message = judge(task, checked, run)
    print(f"  The checker said: {message}")
    if outcome == HARNESS_ERROR or not run.board_ready:
        stop(message)
    if outcome != PASS:
        sys.exit("FAIL: the checker should have passed this program.")


def show_status() -> None:
    run = runner.run_code(
        f"{PROGRAM}\nshow_status({ascii(SCREEN_DRIVER)}, {STATUS!r}, {config.SCREEN_PINS[0]}, "
        f"{config.SCREEN_PINS[1]}, {config.SCREEN_SPEED})\n", timeout=5)
    if run.status != runner.OK or not run.board_ready:
        stop(run.error or run.status)


def stop(problem: str) -> None:
    sys.exit(f"STOPPED: {problem}\nClose other programs that use the board, press EN, and try "
             "again. Unplug USB before you touch any wires.")


def main() -> int:
    checks = [
        ("Did the screen say HELLO in the top left corner?",
         "Showing HELLO...", lambda: run_task(8)),
        ("Did the screen count down 5, 4, 3, 2, 1, 0, with one clear number at a time?",
         "Watch the screen now. It will count down from 5 to 0...", lambda: run_task(10)),
        ("Are these five lines on the screen, easy to read, and not cut off?\n    "
         + "\n    ".join(STATUS),
         "Showing the status display...", show_status),
    ]
    answers = []
    for question, start, show in checks:
        print(f"\n{start}")
        show()
        answers.append(input(f"{question}\n  y or n: ").strip().lower() == "y")
    print(f"\nYou said {sum(answers)} of {len(answers)} matched.")
    return 0 if all(answers) else 1


if __name__ == "__main__":
    sys.exit(main())
