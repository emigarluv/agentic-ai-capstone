"""Runs the self-repair loop on one task. From the project folder:

    esp-venv/bin/python run_task.py 1
    esp-venv/bin/python run_task.py 1 --seed 43

Exit codes: 0 = passed, 1 = failed, 2 = harness problem or wrong options.
"""

import argparse
import sys

from harness import config
from harness.llm import Model, ModelError
from harness.loop import FAILED, PASSED, solve
from tasks import TASKS


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the self-repair loop on one task.")
    parser.add_argument("task", type=int, choices=sorted(TASKS), help="task number")
    parser.add_argument("--seed", type=int, default=config.DEFAULT_SEED)
    args = parser.parse_args()
    task = TASKS[args.task]

    try:
        model = Model(args.seed)
    except ModelError as e:
        print(f"HARNESS PROBLEM: {e}")
        return 2

    if model.context_size != config.CONTEXT_SIZE:
        print(f"HARNESS PROBLEM: the context size is {model.context_size}, but it must be "
              f"{config.CONTEXT_SIZE}. Start llama-server with -c {config.CONTEXT_SIZE}.")
        return 2

    print(f"Task {task.id}: {task.prompt}")
    print(f"Model: {model.name}  Seed: {model.seed}")
    result = solve(task, model)

    print(f"\n{result.result.upper()} after {len(result.outcomes)} counted attempt(s): "
          f"{', '.join(result.outcomes) or 'none'}")
    if result.error:
        print(f"Harness problem: {result.error}")
    print(f"Saved in: {result.folder}")
    return {PASSED: 0, FAILED: 1}.get(result.result, 2)


if __name__ == "__main__":
    sys.exit(main())
