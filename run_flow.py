"""Runs the agent on one task from the terminal, without opening Langflow.

    esp-venv/bin/python run_flow.py 1
    esp-venv/bin/python run_flow.py 1 --seed 43
    esp-venv/bin/python run_flow.py 1 --setup D     (adds documents and skills)
    esp-venv/bin/python run_flow.py 1 --prepared    (prepared replies instead of 7B)
    esp-venv/bin/python run_flow.py 1 --no-status   (don't show the status on the screen)

It creates the run file, then runs langflow_app/agent_flow.json with LFX. Each
request is shown as it's saved or finished. LFX doesn't limit how long a run can take,
but the run's own limits still apply. If LFX stops early, the run is recorded as a
system problem right away.

Set LANGFLOW_PYTHON if Langflow isn't in ~/langflow-env.

Exit codes: 0 = passed, 1 = failed, 2 = system problem or wrong options.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from harness import config, knowledge, runfile, runner
from harness.runfile import Busy, Run
from harness.status import StatusDisplay
from langflow_app import flow_file
from langflow_app.flow_file import FlowError
from tasks import TASKS

PYTHON = Path(os.environ.get("LANGFLOW_PYTHON", "~/langflow-env/bin/python")).expanduser()
STARTER = flow_file.PROJECT / "langflow_app" / "run_lfx.py"
STOP_WAIT = 10    # seconds for LFX to stop before we force it to
CLOSE_WAIT = 120  # seconds for the MCP server to finish and reset the board


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the agent on one task with LFX.")
    parser.add_argument("task", type=int, choices=sorted(TASKS), help="task number")
    parser.add_argument("--seed", type=int, default=config.DEFAULT_SEED)
    parser.add_argument("--prepared", action="store_true",
                        help="practice with prepared replies instead of 7B")
    parser.add_argument("--no-recovery", action="store_true",
                        help="turn off stuck recovery")
    parser.add_argument("--setup", choices=sorted(config.SETUPS), default=config.DEFAULT_SETUP,
                        help="the tools the agent can use")
    parser.add_argument("--no-status", action="store_true",
                        help="don't show the status on the screen")
    args = parser.parse_args()
    return run_once(args.task, args.seed, args.setup, not args.no_recovery, args.prepared,
                    not args.no_status)[0]


def run_once(task: int, seed: int, setup: str, recovery: bool = True,
             prepared: bool = False, status: bool = False) -> tuple[int, Run | None]:
    """Run one task. Return the exit code and the run, or None if it couldn't start."""
    # Check everything before creating the run, so a setup problem can't use one up.
    try:
        flow = flow_file.load()
        flow_file.check(flow)
    except FlowError as e:
        print(f"SETUP PROBLEM: {e}")
        return 2, None
    if not PYTHON.is_file():
        print(f"SETUP PROBLEM: can't find Langflow's Python at {PYTHON}.")
        return 2, None
    if "search_docs" in config.SETUPS[setup] and not knowledge.has_documents():
        print("SETUP PROBLEM: there are no documents in knowledge/docs.")
        return 2, None

    model = config.PRACTICE_MODEL if prepared else config.MODEL_FILE
    try:
        run = runfile.create_run(TASKS[task], seed, model, reset_board,
                                 recovery=recovery, setup=setup)
    except Busy:
        print("A run is still going. Wait for it to finish, then try again.")
        return 2, None
    info = run.read()
    print(f"Task {info['task']}: {info['prompt']}")
    print(f"Model: {info['model']}  Seed: {info['seed']}  Setup: {info['setup']}  "
          f"Recovery: {'on' if info['recovery'] else 'off'}\n")

    display = StatusDisplay(run) if status else None
    try:
        if display:
            display.update()
        error = run_lfx(flow, run, display)
    finally:
        close(run)
    if display:
        display.update(wait=True)
    return report(run, error), run


def run_lfx(flow: dict, run: Run, display: StatusDisplay | None = None) -> str:
    """Run the flow and show its progress. Return LFX's error, or "" if it worked."""
    # The filled-in flow has the private project path, so it's deleted afterward.
    with (tempfile.TemporaryDirectory() as folder, tempfile.TemporaryFile() as output,
          tempfile.TemporaryFile() as errors):
        path = Path(folder) / "flow.json"
        ready = flow_file.fill_in(flow, flow_file.server_settings(),
                                  os.environ.get("MODEL_URL"))
        path.write_text(json.dumps(ready), encoding="utf-8")

        process = subprocess.Popen(
            [str(PYTHON), "-W", "ignore", str(STARTER), "run", str(path),
             run.read()["prompt"], "--format", "text", "--no-human-input"],
            stdin=subprocess.DEVNULL, stdout=output, stderr=errors,
            # Use a temporary Langflow folder and turn off usage tracking. Coder Model
            # runs inside LFX, so it also needs to know where the runs are.
            env={**os.environ, "LANGFLOW_CONFIG_DIR": folder, "DO_NOT_TRACK": "true",
                 "LANGSMITH_TRACING": "false", "ESP32_RUNS_DIR": str(config.RUNS_DIR)},
        )
        shown: dict[int, str] = {}
        try:
            while process.poll() is None:
                show_progress(run, shown)
                if display:
                    display.update()
                time.sleep(0.5)
        finally:
            stop(process)
            show_progress(run, shown)

        if process.returncode == 0:
            return ""
        texts = []
        for file in (errors, output):
            file.seek(0)
            texts.append(file.read().decode("utf-8", errors="replace").strip())
        return next((text for text in texts if text), "LFX didn't say why.")[-1500:]


def show_progress(run: Run, shown: dict[int, str]) -> None:
    """Print each request once when it's saved, and again when it finishes."""
    for request in run.read()["requests"]:
        number, status = request["number"], request["status"]
        if status == runfile.STARTED or shown.get(number) == status:
            continue
        shown[number] = status
        rule = f" (recovery rule {request['rule']})" if request.get("rule") else ""
        if request.get("repair"):
            rule += " (repair)"
        if status == runfile.INVALID:
            print(f"[{number}] invalid reply: {request['problem']}{rule}", flush=True)
        elif status == runfile.SAVED:
            print(f"[{number}] {request['tool']}...{rule}", flush=True)
        else:
            print(f"[{number}] {request['tool']}: {request['result']['outcome']}{rule}",
                  flush=True)


def stop(process: subprocess.Popen) -> None:
    """Stop LFX if it's still running, such as after Ctrl+C."""
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(STOP_WAIT)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def close(run: Run) -> None:
    """If the run never ended, record a system problem.

    The MCP server can still be resetting the board after LFX stops, so wait for it.
    """
    deadline = time.monotonic() + CLOSE_WAIT
    while run.read()["result"] == runfile.RUNNING and time.monotonic() < deadline:
        try:
            runfile.close_active_run(reset_board)
        except Busy:
            time.sleep(0.5)
    if run.read()["result"] == runfile.RUNNING:
        print("The run couldn't be closed. The next run will close it.")


def reset_board() -> None:
    print("The run stopped while it was using the board. Resetting the board...")
    if runner.recover_board() == runner.FAILED:
        print("The board didn't answer. Press EN before the next run.")


def report(run: Run, error: str) -> int:
    info = run.read()
    used = ", ".join(f"{count} {name.replace('_', ' ')}" for name, count in info["used"].items())
    print(f"\n{run.final_message() or 'The run never ended.'}\nUsed: {used}")
    if error:
        print(f"LFX stopped with an error:\n{error}")
    print(f"Saved in: runs/{run.folder.name}")
    return {runfile.PASSED: 0, runfile.FAILED: 1}.get(info["result"], 2)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nStopped. The run was closed.")
        sys.exit(2)
