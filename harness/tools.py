"""The tools for the active run.

The MCP server offers these tools. Each request needs the ID that Coder Model saved
in the run file, and each ID can only run once. If Langflow sends a request again, it
gets the saved result. The limits and results are in the run file, so a server
restart can't change them.

All code still goes through run_safely(), so it must pass the safety filter.
"""

import time

from harness import config, knowledge, runfile, runner, safety
from harness.loop import (BLOCKED, HARNESS_ERROR, PASS, SYNTAX, TIMEOUT, judge, run_details,
                          run_safely, shorten)
from harness.runfile import Run
from harness.runlog import led_csv, output_text
from harness.runner import RunResult
from tasks import TASKS
from tasks.led import led_note
from tasks.screen import screen_note

# How a tool request can end. submit can also return any result from loop.py.
FINISHED = "finished"  # the tool worked. For run_on_board, the code wasn't graded
ERROR = "error"        # run_on_board: the code crashed
INVALID = "invalid"    # the request had a bad value

# The server never runs these requests.
REFUSED = runfile.REFUSED    # it isn't one of the active run's saved requests
RUN_OVER = runfile.RUN_OVER  # the run had already ended

BOARD_STUCK = "The board didn't answer after its reset. Press EN, then try again."


def run_on_board(request_id: str, code: str, seconds: float) -> dict:
    """Run test code and say what happened. This never uses the checker."""
    return _use(request_id, "run_on_board", {"code": code, "seconds": seconds})


def submit(request_id: str, code: str) -> dict:
    """Run the final code and grade it with the task's checker."""
    return _use(request_id, "submit", {"code": code})


def search_docs(request_id: str, query: str) -> dict:
    """Find useful passages in the saved documents."""
    return _use(request_id, "search_docs", {"query": query})


def load_skill(request_id: str, name: str) -> dict:
    """Load a short guide from the approved list."""
    return _use(request_id, "load_skill", {"name": name})


def _use(request_id: str, tool: str, arguments: dict) -> dict:
    # Other copies of the server wait here. If one of them is running this same
    # request, its result is saved by the time this copy continues.
    with runfile.hold("board"):
        run = runfile.active_run()
        if run is None:
            return {"outcome": REFUSED, "message": "There's no active run."}

        status, request = run.start_request(request_id, tool, arguments)
        if status == runfile.FINISHED:
            return request["result"]
        if status == runfile.STARTED:
            # We have the lock, so nothing is handling this request now. The first try
            # stopped partway, and its code could still be running on the board.
            runner.recover_board()
            return run.finish_request(request_id, HARNESS_ERROR,
                                      "The first try of this request never finished.")
        if status == runfile.CHANGED:
            return run.finish_request(request_id, HARNESS_ERROR,
                                      "The request changed after it was saved.")
        if status != runfile.SAVED:
            return {"outcome": status, "message": "This request can't be used in the active run."}

        start = time.monotonic()
        board = None
        copy = run.find_failed_copy(request)
        try:
            if copy:  # stuck recovery, rule 1
                if "code" in request["arguments"]:
                    run.save(request["number"], "code.py", request["arguments"]["code"])
                outcome = copy["result"]["outcome"]
                message = (f"This is a repeat of request {copy['number']}, which failed. "
                           f"It didn't run again.\n{copy['result']['message']}")
            else:
                outcome, message, board = _run(run, request)
        except Exception as e:
            # A mistake in our code isn't the model's fault.
            outcome, message = HARNESS_ERROR, f"The harness had an error: {e!r}"
        # A problem that isn't the model's fault doesn't use a submission. Neither does
        # empty code.
        submitted = tool == "submit" and outcome not in (HARNESS_ERROR, INVALID)
        return run.finish_request(
            # Passages and guides already have their own size limits.
            request_id, outcome, shorten(message) if "code" in arguments else message,
            board_runs=int(board is not None),  # blocked code never reaches the board
            submissions=int(submitted),
            seconds=time.monotonic() - start,
            details=run_details(board),
            repeat_of=copy["number"] if copy else None,
        )


def _run(run: Run, request: dict) -> tuple[str, str, RunResult | None]:
    """Do what a request asks. Return its outcome, a message, and the board run."""
    data = run.read()
    if request["tool"] not in data["tools"]:
        return INVALID, "That tool isn't available in this run.", None
    if request["tool"] == "search_docs":
        passages = knowledge.search(request["arguments"]["query"])
        return FINISHED, "\n\n---\n\n".join(passages) or "No passages found.", None
    if request["tool"] == "load_skill":
        guide = knowledge.load_skill(request["arguments"]["name"])
        if guide is None:
            return INVALID, f"Available skills: {', '.join(knowledge.skill_names())}.", None
        return FINISHED, guide, None

    task = TASKS[data["task"]]  # chosen by the harness, never by the model
    is_submit = request["tool"] == "submit"
    code = request["arguments"]["code"]
    seconds = task.timeout if is_submit else request["arguments"]["seconds"]
    if not code.strip():
        return INVALID, "code is empty.", None
    if not is_submit and not 1 <= seconds <= config.MAX_RUN_SECONDS:
        return (INVALID, f"seconds must be a number from 1 to {config.MAX_RUN_SECONDS}.",
                None)

    run.save(request["number"], "code.py", code)
    checked, board = run_safely(code, seconds, task.watch_led)
    if board is not None:
        run.save(request["number"], "output.txt", output_text(board.lines))
        if task.watch_led:
            run.save(request["number"], "led.csv", led_csv(board.led))

    if is_submit:
        outcome, message = judge(task, checked, board)
        # A pass still counts if the board gets stuck afterward.
        if board is not None and not board.board_ready and outcome not in (PASS, HARNESS_ERROR):
            outcome, message = HARNESS_ERROR, BOARD_STUCK
        return outcome, message, board

    if board is None:
        return (SYNTAX if checked.status == safety.SYNTAX else BLOCKED), checked.message, None
    if board.status == runner.HARNESS_ERROR:
        return HARNESS_ERROR, board.error, board
    if not board.board_ready:
        return HARNESS_ERROR, BOARD_STUCK, board
    outcome = {runner.OK: FINISHED, runner.ERROR: ERROR, runner.TIMEOUT: TIMEOUT}[board.status]
    return outcome, _describe(board, seconds), board


def _describe(run: RunResult, seconds: float) -> str:
    """Say what happened. After a crash, the output includes the board's error."""
    parts = []
    if run.status == runner.TIMEOUT:
        parts.append(f"TIMEOUT: the program was still running after {seconds:g} s.")
    parts.append("Output:\n" + ("\n".join(line.text for line in run.lines) or "(none)"))
    parts += [f"\n{note}" for note in (led_note(run), screen_note(run)) if note]
    return "\n".join(parts)
