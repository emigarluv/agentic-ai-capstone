"""Starts a new agent run. Do this before each run in Langflow. From the project folder:

    esp-venv/bin/python start_run.py 1
    esp-venv/bin/python start_run.py 1 --prepared    (prepared replies instead of 7B)

Then send the task in a new chat in Langflow. If the last run stopped early, this
records it as a system problem. If nothing was sent to the model, it's marked unused.

Exit codes: 0 = started, 2 = a run is still going or wrong options.
"""

import argparse
import sys

from harness import config, runfile, runner
from tasks import TASKS


def reset_board() -> None:
    print("The last run stopped while it was using the board. Resetting the board...")
    if runner.recover_board() == runner.FAILED:
        print("The board didn't answer. Press EN before you use this run.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Start a new agent run.")
    parser.add_argument("task", type=int, choices=sorted(TASKS), help="task number")
    parser.add_argument("--seed", type=int, default=config.DEFAULT_SEED)
    parser.add_argument("--prepared", action="store_true",
                        help="practice with prepared replies instead of 7B")
    parser.add_argument("--no-recovery", action="store_true",
                        help="turn off stuck recovery")
    parser.add_argument("--setup", choices=sorted(config.SETUPS), default=config.DEFAULT_SETUP,
                        help="the tools the agent can use")
    args = parser.parse_args()

    last = runfile.active_run()
    was_running = last is not None and last.read()["result"] == runfile.RUNNING
    try:
        run = runfile.create_run(TASKS[args.task], args.seed,
                                 config.PRACTICE_MODEL if args.prepared else config.MODEL_FILE,
                                 reset_board, recovery=not args.no_recovery,
                                 setup=args.setup)
    except runfile.Busy:
        print("A run is still going. Wait for it to finish, or stop it in Langflow. "
              "Then try again.")
        return 2

    if was_running:
        print(f"Closed {last.folder.name}: {last.read()['result']}")
    info = run.read()
    print(f"Started {run.folder.name}")
    print(f"Task {info['task']}, seed {info['seed']}, model: {info['model']}")
    print(f"\nSend this in a new chat in Langflow:\n\n{info['prompt']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
