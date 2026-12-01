"""Compares the systems on the tasks, one run at a time, and combines the results.

    esp-venv/bin/python evaluate.py step8 --systems A D
    esp-venv/bin/python evaluate.py test --tasks 1 2 --systems V1 A-off

The systems:
    V1        Version 1, the baseline: a simple retry loop with no tools
    A to D    the agent with that setup's tools (see harness/config.py) and recovery on
    A-off     setup A with recovery off

This saves results/NAME.json and results/NAME.md after each run. If there's a system
problem, it stops and keeps that run. Add --resume to run the same command again: it
skips the finished runs and repeats the one with the problem. It only continues if the
code is the same. Otherwise, it never replaces earlier results.

Seeds 201 to 203 only work with --final, so they can't be used by mistake.

Exit codes: 0 = every run finished, 2 = system problem or wrong options.
"""

import argparse
import hashlib
import json
import sys
import time
from collections import Counter

import run_flow
from harness import config, loop, runfile
from harness.llm import Model, ModelError
from langflow_app.flow_file import PROJECT
from tasks import TASKS

RESULTS = PROJECT / "results"
FINAL_SEEDS = {201, 202, 203}
SYSTEMS = {"V1": None, "A-off": ("A", False), **{name: (name, True) for name in config.SETUPS}}
# Everything that could change a result. This doesn't include tests or results.
CODE = ("*.py", "harness/*.py", "tasks/*.py", "board/*.py", "agent/*", "knowledge/**/*.*",
        "langflow_app/*.py", "langflow_app/*.json")


def code_version() -> str:
    """Return a short SHA-256 of the project code, so we know which version ran."""
    digest = hashlib.sha256()
    for path in sorted({path for pattern in CODE for path in PROJECT.glob(pattern)}):
        if not path.name.startswith("test_"):
            digest.update(f"{path.relative_to(PROJECT)}\n".encode() + path.read_bytes() + b"\n")
    return digest.hexdigest()[:12]


def run_system(system: str, task: int, seed: int) -> tuple[int, dict | None]:
    """Run one task. Return the exit code and the results, if the run started."""
    start = time.monotonic()
    if system == "V1":
        code, row = run_version_1(task, seed)
    else:
        setup, recovery = SYSTEMS[system]
        code, run = run_flow.run_once(task, seed, setup, recovery)
        row = summarize(run) if run is not None else None
    if row is not None:
        row = {"system": system, **row, "total_seconds": round(time.monotonic() - start, 1)}
    return code, row


def run_version_1(task: int, seed: int) -> tuple[int, dict | None]:
    print(f"Task {task}: {TASKS[task].prompt}\nSystem: Version 1  Seed: {seed}")
    try:
        model = Model(seed)
    except ModelError as e:
        print(f"SETUP PROBLEM: {e}")
        return 2, None
    if (model.name, model.context_size) != (config.MODEL_FILE, config.CONTEXT_SIZE):
        print(f"SETUP PROBLEM: the server has {model.name} with a context size of "
              f"{model.context_size}.")
        return 2, None
    result = loop.solve(TASKS[task], model, config.RUNS_DIR, show=lambda text: None)
    print(f"{result.result}: {', '.join(result.outcomes)} {result.error}".strip())
    passed = result.result == loop.PASSED
    repaired = passed and len(result.outcomes) > 1
    # A pass still counts if the board gets stuck afterward, but the next run can't start.
    code = 2 if result.error or result.result == loop.HARNESS_ERROR else 0
    return code, {
        "task": task, "seed": seed, "result": result.result, "outcomes": result.outcomes,
        "first_submission_pass": passed and not repaired, "repaired": repaired,
        "fixed": repaired, "submissions": len(result.outcomes),
        "folder": result.folder.rsplit("/", 1)[-1]}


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
        "repair_prompts": sum(bool(r.get("repair")) for r in requests),
        # It passed, but at least one program or submission failed first.
        "fixed": data["result"] == runfile.PASSED and any(
            r["status"] == runfile.FINISHED and "code" in r["arguments"]
            and r["result"]["outcome"] not in ("pass", "finished") for r in requests),
        "rules_used": dict(Counter(str(r["rule"]) for r in requests if r.get("rule"))),
        "model_seconds": round(sum(r["model_seconds"] for r in requests), 1),
        "tool_seconds": round(sum(r.get("tool_seconds", 0) for r in requests), 1),
        "folder": run.folder.name,
    }


def make_table(rows: list[dict]) -> str:
    """Make one line for each system. System problems don't count as the model's failures."""
    tasks = sorted({row["task"] for row in rows})
    lines = ["# Results", "",
             "| System | " + " | ".join(f"Task {task}" for task in tasks)
             + " | Passed | First submission | Repairs | Fixed |",
             "|---" * (len(tasks) + 5) + "|"]
    for system in (name for name in SYSTEMS if any(r["system"] == name for r in rows)):
        group = [r for r in rows if r["system"] == system]
        counted = [r for r in group if r["result"] in (runfile.PASSED, runfile.FAILED)]
        cells = [_passes([r for r in counted if r["task"] == task]) for task in tasks]
        lines.append(f"| {system} | " + " | ".join(cells) + f" | {_passes(counted)} | "
                     + " | ".join(str(sum(r[name] for r in counted)) for name in
                                  ("first_submission_pass", "repaired", "fixed")) + " |")
    problems = [r for r in rows if r["result"] not in (runfile.PASSED, runfile.FAILED)]
    lines += ["",
              "- **First submission:** passed the first time it was graded.",
              "- **Repairs:** passed after a failed submission.",
              "- **Fixed:** passed after a program failed in a test or a submission. This "
              "includes repairs. Version 1 has no tests, so its count is the same as Repairs.",
              f"- **System problems:** {len(problems)}. They're saved, but not counted above."]
    lines += [f"    - {r['system']}, task {r['task']}, seed {r['seed']}: `{r['folder']}`"
              for r in problems]
    lines += ["", "Code version: " + ", ".join(sorted({f"`{r['code']}`" for r in rows}))]
    return "\n".join(lines) + "\n"


def _passes(rows: list[dict]) -> str:
    if not rows:
        return "not run"
    return f"{sum(r['result'] == runfile.PASSED for r in rows)} of {len(rows)}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run tasks and combine the results.")
    parser.add_argument("name", help="a new name for the results, such as step8")
    parser.add_argument("--tasks", type=int, nargs="+", choices=sorted(TASKS),
                        default=sorted(TASKS))
    parser.add_argument("--systems", nargs="+", choices=list(SYSTEMS),
                        default=["V1", "A-off", "A", "D"])
    parser.add_argument("--seeds", type=int, nargs="+", default=[config.DEFAULT_SEED])
    parser.add_argument("--resume", action="store_true", help="continue the same command")
    parser.add_argument("--final", action="store_true", help="allow seeds 201 to 203")
    args = parser.parse_args()

    if FINAL_SEEDS & set(args.seeds) and not args.final:
        print("Seeds 201 to 203 are only for the final evaluation.")
        return 2
    version = code_version()
    data, table = RESULTS / f"{args.name}.json", RESULTS / f"{args.name}.md"
    rows = []
    if args.resume and data.exists():
        rows = json.loads(data.read_text())
        if {row["code"] for row in rows} != {version}:
            print("The code changed after those runs, so this can't continue.")
            return 2
    elif data.exists() or table.exists():
        print(f"There are already results named {args.name}. Use a new name or --resume.")
        return 2

    done = {(r["seed"], r["system"], r["task"]) for r in rows
            if r["result"] in (runfile.PASSED, runfile.FAILED)}
    plan = [(seed, system, task) for seed in args.seeds for system in args.systems
            for task in args.tasks]
    for number, (seed, system, task) in enumerate(plan, start=1):
        if (seed, system, task) in done:
            continue
        print(f"\n=== Run {number} of {len(plan)}: {system} ===", flush=True)
        code, row = run_system(system, task, seed)
        if row is not None:
            rows.append({**row, "code": version})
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
