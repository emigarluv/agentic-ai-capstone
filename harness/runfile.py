"""The run file: one agent run's task, settings, limits, progress, and evidence.

Coder Model and the MCP server run in different programs, and Langflow can restart
the server or start another copy. They all use this file, so the limits never reset.
7B can't read or change it.

    runs/.active         the name of the current run's folder
    runs/.turn_lock      held while Coder Model is waiting for 7B
    runs/.board_lock     held while the MCP server handles a request
    runs/.file_lock      held for a moment while a run file changes
    runs/2026-12-01_170000_agent_task01_seed42/
        run.json         the run file
        request_01/      one folder for each of 7B's replies
            prompt.json  everything 7B was sent
            reply.txt    exactly what it replied
            model.json   whether the reply could be used, and how long it took
            code.py      the code from a valid request
            output.txt   what the board printed and when, if the code ran
            led.csv      the pin spy's LED readings, if the task uses the spy
            result.json  what the tool returned, and details of the board run

Stuck recovery helps when the model keeps repeating itself. It never gives hints.

    Rule 1: if a request that failed is sent again, the server returns the saved
            result and says it's a repeat. The code doesn't run again.
    Rule 2: if a reply is cut off, or is a copy of an earlier invalid reply, Coder
            Model leaves it out of the next prompt.
    Rule 3: if two replies in a row use rule 1 or 2, the next one uses a higher
            temperature. Then the normal temperature is used again.
    Rule 4: if the model sends an exact copy of a failed program, Coder Model asks it to
            repair the program. The short prompt has the task, the program, its real
            result, and any help the model looked up. The model says what caused the
            result, then writes the fixed program. It goes to the same tool. The prompts
            stay like this until a program runs without a problem. Normal prompts also
            leave out the copies.
            If the model sends an exact copy of an invalid reply, it may be having trouble
            putting code in JSON. Coder Model sends it the task and asks for a program in
            normal Python. Coder Model sends that program to submit if the copied reply
            asked for it. Otherwise, it tests the program with run_on_board.

Each request saves the rule it used and its temperature. The limits stay the same.

Coder Model also uses this file inside Langflow, which doesn't have the board
packages. Only import Python's own modules, config, and runlog here.
"""

import fcntl
import json
import os
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from harness import config
from harness.runlog import new_folder

# How a run can end. The first three are the same as in loop.py.
PASSED = "passed"
FAILED = "failed"                # it reached a limit
HARNESS_ERROR = "harness_error"  # a system problem, so it's not the model's fault
UNUSED = "unused"                # the model was never asked anything
RUNNING = "running"              # it hasn't ended

# What can happen to a request.
INVALID = "invalid"    # the reply couldn't be used, so no tool got it
SAVED = "saved"        # valid, but the server hasn't started it
STARTED = "started"    # the server started it
FINISHED = "finished"  # its result is saved

# Other answers from start_request().
REFUSED = "refused"    # it isn't one of this run's saved requests
CHANGED = "changed"    # it's saved, but with a different tool or inputs
RUN_OVER = "run_over"  # the run ended before the server started it

MAX_HELP = 2  # how many passages or guides a repair prompt can include


class RunError(Exception):
    """This message can't be used for the active run. The run file doesn't change."""


class Busy(Exception):
    """Another program is using the run or the board."""


@contextmanager
def hold(name: str, wait: bool = True):
    """Hold a lock that works across programs.

    macOS releases the lock if the program stops, so a crash can't leave it locked.
    Always take these locks in the same order: turn, board, then file.
    """
    config.RUNS_DIR.mkdir(parents=True, exist_ok=True)
    with open(config.RUNS_DIR / f".{name}_lock", "a") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            raise Busy(f"Another program is using the {name} lock.") from None
        yield


# --- Starting and closing runs ---

def create_run(task, seed: int, model: str, reset_board: Callable[[], object],
               recovery: bool = True, setup: str = config.DEFAULT_SETUP) -> "Run":
    """Start a new run and make it the active one. Every run starts this way.

    If the last run never ended, this closes it first. Raises Busy if it's still going.
    """
    with hold("turn", wait=False), hold("board", wait=False):
        _close_active_run(reset_board)
        started = datetime.now()
        kind = "agent" if model == config.MODEL_FILE else "practice"
        folder = new_folder(config.RUNS_DIR, f"{started:%Y-%m-%d_%H%M%S}_{kind}"
                                             f"_task{task.id:02d}_seed{seed}")
        _write(folder / "run.json", _to_json({
            "started": started.isoformat(timespec="seconds"),
            "kind": kind,
            "task": task.id,
            "name": task.name,
            "prompt": task.prompt,
            "timeout": task.timeout,
            "model": model,
            "seed": seed,
            "temperature": config.TEMPERATURE,
            "setup": setup,
            "tools": config.SETUPS[setup],
            "recovery": recovery,
            "recovery_temperature": config.RECOVERY_TEMPERATURE,
            "max_tokens": config.MAX_TOKENS,
            "context_size": config.CONTEXT_SIZE,
            "limits": {"tool_requests": config.MAX_TOOL_REQUESTS,
                       "board_runs": config.MAX_BOARD_RUNS,
                       "submissions": config.MAX_ATTEMPTS},
            "used": {"tool_requests": 0, "board_runs": 0, "submissions": 0},
            "prompts": 0,  # how many times the model was asked
            "result": RUNNING,
            "ended_by": "",
            "error": "",
            "requests": [],
        }))
        with hold("file"):
            _write(config.RUNS_DIR / ".active", folder.name)
        return Run(folder)


def close_active_run(reset_board: Callable[[], object]) -> None:
    """Close a run that stopped early, such as when the Agent has an error.

    Raises Busy if the run is still going.
    """
    with hold("turn", wait=False), hold("board", wait=False):
        _close_active_run(reset_board)


def _close_active_run(reset_board: Callable[[], object]) -> None:
    run = active_run()
    if run is None or run.read()["result"] != RUNNING:
        return
    with run.change() as data:
        stopped_on_board = any(r["status"] == STARTED for r in data["requests"])
        if data["prompts"]:
            _end(data, HARNESS_ERROR, "system_problem",
                 "The Agent stopped before the run ended.")
        else:
            _end(data, UNUSED, "never_started")
    if stopped_on_board:  # the code might still be running
        reset_board()


def active_run() -> "Run | None":
    try:
        name = (config.RUNS_DIR / ".active").read_text().strip()
    except FileNotFoundError:
        return None
    run = Run(config.RUNS_DIR / name)
    return run if name and (run.folder / "run.json").is_file() else None


# --- One run ---

class Run:
    def __init__(self, folder: Path):
        self.folder = folder

    def read(self) -> dict:
        return json.loads((self.folder / "run.json").read_text())

    @contextmanager
    def change(self):
        """Change the run file. Only one program can do this at a time.

        If something goes wrong partway through, nothing changes.
        """
        with hold("file"):
            data = self.read()
            yield data
            _write(self.folder / "run.json", _to_json(data))

    def save(self, number: int, name: str, content) -> None:
        """Save evidence for one request. Text stays as it is, and the rest becomes JSON."""
        folder = self.folder / f"request_{number:02d}"
        folder.mkdir(exist_ok=True)
        _write(folder / name, content if isinstance(content, str)
               else _to_json(content, ensure_ascii=False))

    def stop(self, error: str) -> None:
        """End the run because of a system problem."""
        with self.change() as data:
            _end(data, HARNESS_ERROR, "system_problem", error)

    def final_message(self) -> str:
        """Say how the run ended. Return "" if it's still running."""
        data = self.read()
        if data["result"] == RUNNING:
            return ""
        if data["result"] == PASSED:
            return f"Run over: passed on submission {data['used']['submissions']}."
        if data["result"] == FAILED:
            name = data["ended_by"]
            return (f"Run over: failed. It reached the limit of {data['limits'][name]} "
                    f"{name.replace('_', ' ')}.")
        return f"Run over: {data['error'] or 'it was never used.'}"

    # --- Used by Coder Model ---

    def check_chat(self, user_messages: list[str], ids: list[str]) -> None:
        """Make sure this chat has the right task and is the only chat in the run.

        ids are the requests the chat already has. They must match the run file. This
        also stops the run if the Agent restarts its conversation after an error.
        """
        data = self.read()
        if [m.split() for m in user_messages] != [data["prompt"].split()]:
            raise RunError(f"Send only this message for the active run: {data['prompt']}")
        valid = [r for r in data["requests"] if r["status"] != INVALID]
        if ids != [r["id"] for r in valid] or (data["prompts"] and not ids):
            raise RunError("This run was already used in another chat. "
                           "Use start_run.py to start a new one.")
        if valid and valid[-1]["status"] != FINISHED:
            self.stop("The last request has no saved result from the MCP server.")

    def next_temperature(self) -> float:
        """Rule 3: return the temperature for the next reply."""
        data = self.read()
        last_two = data["requests"][-2:]
        if (data.get("recovery") and len(last_two) == 2
                and all(request.get("rule") for request in last_two)
                and last_two[-1]["temperature"] == data["temperature"]):
            return data["recovery_temperature"]
        return data["temperature"]

    def repeats_invalid_reply(self, reply: str) -> bool:
        """Say whether this is a copy of an earlier invalid reply."""
        new = reply.encode("utf-8", errors="replace")  # how replies are saved
        return any(
            (self.folder / f"request_{r['number']:02d}" / "reply.txt").read_bytes() == new
            for r in self.read()["requests"] if r["status"] == INVALID)

    def save_prompt(self, chat: list[dict]) -> int:
        """Save what the model is about to be sent. Return the request's number."""
        with self.change() as data:
            number = len(data["requests"]) + 1
            self.save(number, "prompt.json", chat)
            data["prompts"] += 1
        return number

    def find_repair(self) -> dict | None:
        """Rule 4: return the failed program to repair, or None to continue normally.

        The result is the one from when the program really ran, not from a copy.
        """
        data = self.read()
        requests = data["requests"]
        if not data.get("recovery") or not requests:
            return None
        last = requests[-1]
        if (last["status"] != FINISHED or "code" not in last["arguments"]
                or last["result"]["outcome"] in ("pass", "finished")
                or not (last["rule"] == 1 or last.get("repair"))):
            return None
        first = requests[last["repeat_of"] - 1] if last["repeat_of"] else last
        found = [r["result"]["message"] for r in requests if r["status"] == FINISHED
                 and "code" not in r["arguments"] and r["result"]["outcome"] == "finished"]
        return {"task": data["prompt"], "tool": last["tool"], "arguments": last["arguments"],
                "outcome": first["result"]["outcome"], "message": first["result"]["message"],
                "help": list(dict.fromkeys(found))[-MAX_HELP:]}

    def copied_programs(self) -> set[str]:
        """Rule 4: return the IDs of requests that only copied a failed program."""
        data = self.read()
        return {r["id"] for r in data["requests"] if data.get("recovery")
                and r["status"] == FINISHED and r["rule"] == 1 and "code" in r["arguments"]}

    def save_valid_reply(self, number: int, reply: str, details: dict,
                         tool: str, arguments: dict, repair: bool = False) -> str:
        """Save a valid request so the server can run it. Return its new ID."""
        request_id = f"call_{uuid4().hex}"
        self._save_reply(number, reply, {"valid": True, **details}, {
            "id": request_id, "status": SAVED, "tool": tool, "arguments": arguments,
            "repair": repair})
        return request_id

    def save_invalid_reply(self, number: int, reply: str, details: dict,
                           problem: str, is_submission: bool,
                           rule: int | None = None) -> None:
        """Save and count a reply that can't be used. This can end the run."""
        self._save_reply(number, reply,
                         {"valid": False, "problem": problem, "rule": rule, **details},
                         {"id": None, "status": INVALID, "problem": problem, "rule": rule},
                         submissions=int(is_submission))

    def _save_reply(self, number: int, reply: str, details: dict, request: dict,
                    submissions: int = 0) -> None:
        with self.change() as data:
            self.save(number, "reply.txt", reply)
            self.save(number, "model.json", details)
            data["requests"].append({"number": number, **request,
                                     "model_seconds": details["seconds"],
                                     "temperature": details.get("temperature")})
            data["used"]["tool_requests"] += 1
            data["used"]["submissions"] += submissions
            if request["status"] == INVALID:
                _check_limits(data)  # a valid request still gets to run first

    # --- Used by the MCP server, which must hold the board lock ---

    def start_request(self, request_id: str, tool: str, arguments: dict) -> tuple[str, dict]:
        """Mark a saved request as started, so it can only run once.

        Return SAVED and the request if it should run now. Any other answer means it
        must not run.
        """
        with self.change() as data:
            request = _find(data, request_id)
            if request is None:
                return REFUSED, {}
            status = request["status"]
            if (request["tool"], request["arguments"]) != (tool, arguments):
                return (REFUSED if status == FINISHED else CHANGED), {}
            # Check this before the end of the run, in case the result of a pass got lost.
            if status == SAVED and data["result"] != RUNNING:
                return RUN_OVER, {}
            if status == SAVED:
                request["status"] = STARTED
            return status, dict(request)

    def find_failed_copy(self, request: dict) -> dict | None:
        """Rule 1: return the first failed request with the same tool and inputs."""
        data = self.read()
        if not data.get("recovery"):
            return None
        same = (r for r in data["requests"]
                if r["status"] == FINISHED and r["number"] < request["number"]
                and (r["tool"], r["arguments"]) == (request["tool"], request["arguments"]))
        # "finished" only means the code ran, so it's fine to run it again.
        return next((r for r in same if r["result"]["outcome"] not in ("pass", "finished")),
                    None)

    def finish_request(self, request_id: str, outcome: str, message: str, *,
                       board_runs: int = 0, submissions: int = 0, seconds: float = 0.0,
                       details: dict | None = None, repeat_of: int | None = None) -> dict:
        """Count and save a request's result. If it's sent again, it gets this result."""
        with self.change() as data:
            request = _find(data, request_id)
            data["used"]["board_runs"] += board_runs
            data["used"]["submissions"] += submissions
            if outcome == "pass":
                _end(data, PASSED, "pass")
            elif outcome == HARNESS_ERROR:
                _end(data, HARNESS_ERROR, "system_problem", message)
            else:
                _check_limits(data)

            result = {"outcome": outcome, "message": message}
            for name, limit in data["limits"].items():
                result[f"{name}_left"] = max(0, limit - data["used"][name])
            result["run_over"] = data["result"] != RUNNING
            request.update(status=FINISHED, result=result, tool_seconds=round(seconds, 3),
                           rule=1 if repeat_of else None, repeat_of=repeat_of)
            self.save(request["number"], "result.json",
                      {**result, "seconds": round(seconds, 3), "run": details,
                       "rule": request["rule"], "repeat_of": repeat_of})
        return result


def _find(data: dict, request_id: str) -> dict | None:
    return next((r for r in data["requests"] if r["id"] and r["id"] == request_id), None)


def _check_limits(data: dict) -> None:
    for name, limit in data["limits"].items():
        if data["used"][name] >= limit:
            _end(data, FAILED, name)


def _end(data: dict, result: str, ended_by: str, error: str = "") -> None:
    if data["result"] == RUNNING:  # a run can only end once
        data.update(result=result, ended_by=ended_by, error=error,
                    ended=datetime.now().isoformat(timespec="seconds"))


def _to_json(content, ensure_ascii: bool = True) -> str:
    return json.dumps(content, indent=2, ensure_ascii=ensure_ascii) + "\n"


def _write(path: Path, text: str) -> None:
    """Replace a file all at once, so other programs never see half of it."""
    new = path.with_name(f".{path.name}.{uuid4().hex}.new")
    # errors="replace" keeps one odd character from stopping the run.
    new.write_text(text, encoding="utf-8", errors="replace", newline="")
    os.replace(new, path)
