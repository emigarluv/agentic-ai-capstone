"""Compares the simulator with results from the real ESP32. No board or model needed.

    esp-venv/bin/python -m experiments.check_sim
"""

import sys
from pathlib import Path

from experiments import sim_board
from harness import runner
from harness.loop import PASS, TIMEOUT, WRONG_BEHAVIOR, judge, run_safely
from tasks import TASKS

PROJECT = Path(__file__).resolve().parent.parent
PROGRAMS = PROJECT / "tests" / "solutions" / "task02"
REAL_RUN = PROJECT / "runs" / "2026-11-29_220423_task02_seed42" / "attempt_1"


def main() -> int:
    runner.run_code = sim_board.run_code
    # On the real board, all the good programs passed, all the bad ones failed
    # the checker, and the model's seed 42 program timed out.
    cases = [(path, PASS if path.name.startswith("good") else WRONG_BEHAVIOR)
             for path in sorted(PROGRAMS.glob("*.py"))] + [(REAL_RUN / "code.py", TIMEOUT)]
    task, matches = TASKS[2], 0
    for path, real in cases:
        checked, run = run_safely(path.read_text(), task.timeout, task.watch_led)
        simulated, _ = judge(task, checked, run)
        matches += simulated == real
        print(f"{'MATCH' if simulated == real else 'DIFFERENT'}: {path.name}: "
              f"board={real}, simulator={simulated}")
    print(f"\n{matches} of {len(cases)} match")
    return 0 if matches == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
