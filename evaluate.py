"""Runs tasks with different setups, one at a time, and combines the results.

    esp-venv/bin/python evaluate.py step7
    esp-venv/bin/python evaluate.py test --tasks 1 2 --setups A D

This saves results/step7.json and results/step7.md after each run. It stops if there's
a system problem. It never replaces earlier results, so each test needs a new name.
Seeds 201 to 203 only work with --final, so they can't be used by mistake.

Exit codes: 0 = every run finished, 2 = system problem or wrong options.
"""

import argparse
import json
import sys
from collections import Counter

import run_flow
from harness import config, runfile
from langflow_app.flow_file import PROJECT
from tasks import TASKS

RESULTS = PROJECT / "results"
FINAL_SEEDS = {201, 202, 203}


def summarize(run: runfile.Run) -> dict:
    """Get one run's results from its saved file."""
    data = run.read()
    requests = data["requests"]
    # Every submission that was used, in order. Some came from invalid replies.
    failed_submissions = data["used"]["submissions"] - (data["result"] == runfile.PASSED)
    return {
        "task": data["task"], "setup": data["setup"], "seed": data["seed"],
        "recovery": data["recovery"], "result": data["result"], "ended_by": data["ended_by"],
        "first_submission_pass": data["result"] == runfile.PASSED and not failed_submissions,
        "repaired": data["result"] == runfile.PASSED and failed_submissions > 0,
        **data["used"],
        "invalid_replies": sum(r["status"] == runfile.INVALID for r in requests),
        "tools_used": dict(Counter(r["tool"] for r in requests
                                   if r["status"] == runfile.FINISHED)),
        "rules_used": dict(Counter(str(r["rule"]) for r in requests if r.get("rule"))),
        "model_seconds": round(sum(r["model_seconds"] for r in requests), 1),
        "tool_seconds": round(sum(r.get("tool_seconds", 0) for r in requests), 1),
        "folder": run.folder.name,
    }


def make_table(rows: list[dict]) -> str:
    tasks = sorted({row["task"] for row in rows})
    lines = ["# Results", "",
             "| Setup | Recovery | " + " | ".join(f"Task {task}" for task in tasks)
             + " | Passed | First submission | Repairs |",
             "|---" * (len(tasks) + 5) + "|"]
    for setup, recovery in sorted({(row["setup"], row["recovery"]) for row in rows}):
        group = [r for r in rows if (r["setup"], r["recovery"]) == (setup, recovery)]
        cells = []
        for task in tasks:
            results = [r["result"] for r in group if r["task"] == task]
            cells.append(", ".join(results) or "not run")
        # System problems are listed, but they don't count as the model's failures.
        counted = [r for r in group if r["result"] in (runfile.PASSED, runfile.FAILED)]
        lines.append(
            f"| {setup} | {'on' if recovery else 'off'} | " + " | ".join(cells)
            + f" | {sum(r['result'] == runfile.PASSED for r in counted)} of {len(counted)}"
            + f" | {sum(r['first_submission_pass'] for r in counted)}"
            + f" | {sum(r['repaired'] for r in counted)} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run tasks and combine the results.")
    parser.add_argument("name", help="a new name for the results, such as step7")
    parser.add_argument("--tasks", type=int, nargs="+", choices=sorted(TASKS),
                        default=sorted(TASKS))
    parser.add_argument("--setups", nargs="+", choices=sorted(config.SETUPS),
                        default=sorted(config.SETUPS))
    parser.add_argument("--seeds", type=int, nargs="+", default=[config.DEFAULT_SEED])
    parser.add_argument("--no-recovery", action="store_true")
    parser.add_argument("--final", action="store_true", help="allow seeds 201 to 203")
    args = parser.parse_args()

    if FINAL_SEEDS & set(args.seeds) and not args.final:
        print("Seeds 201 to 203 are only for the final evaluation.")
        return 2
    data, table = RESULTS / f"{args.name}.json", RESULTS / f"{args.name}.md"
    if data.exists() or table.exists():
        print(f"There are already results named {args.name}. Use a new name.")
        return 2

    plan = [(seed, setup, task) for seed in args.seeds for setup in args.setups
            for task in args.tasks]
    rows = []
    for number, (seed, setup, task) in enumerate(plan, start=1):
        print(f"\n=== Run {number} of {len(plan)} ===")
        code, run = run_flow.run_once(task, seed, setup, not args.no_recovery)
        if run is not None:
            rows.append(summarize(run))
            RESULTS.mkdir(exist_ok=True)
            data.write_text(json.dumps(rows, indent=2) + "\n")
            table.write_text(make_table(rows))
        if code not in (0, 1):
            print(f"\nSTOPPED at run {number} of {len(plan)} because of a system problem.")
            return 2

    print(f"\n{make_table(rows)}\nAll {len(plan)} runs finished. "
          f"Saved in results/{args.name}.md")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nStopped. The finished runs were saved.")
        sys.exit(2)
