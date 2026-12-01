"""The board tools for one run of one task.

The MCP server offers these tools to the model. All code still goes through
run_safely(), so it must pass the safety filter. The limits are kept here, so
every program that connects to the server must follow them.
"""

import threading
from dataclasses import dataclass

from harness import config, runner, safety
from harness.loop import (BLOCKED, HARNESS_ERROR, PASS, SYNTAX, TIMEOUT, judge, run_safely,
                          shorten)
from harness.runner import RunResult
from tasks.base import Task
from tasks.led import led_note

# How a tool call can end. submit can also return any result from loop.py.
FINISHED = "finished"  # run_on_board: the code finished, but it wasn't graded
ERROR = "error"        # run_on_board: the code crashed
INVALID = "invalid"    # the request had a bad value
RUN_OVER = "run_over"  # the run had already ended

BOARD_STUCK = "The board didn't answer after its reset. Press EN, then try again."


@dataclass
class ToolResult:
    """What a tool call returns. The model can see every field."""
    outcome: str
    message: str
    board_runs_left: int
    submissions_left: int
    run_over: bool  # the code passed, a limit was reached, or the harness had a problem


class BoardTools:
    def __init__(self, task: Task):
        self._task = task  # chosen by the harness, never by the model
        self._board_runs_left = config.MAX_BOARD_RUNS
        self._submissions_left = config.MAX_ATTEMPTS
        self._over = False
        self._lock = threading.Lock()  # the board can only run one program at a time

    def run_on_board(self, code: str, seconds: float) -> ToolResult:
        """Run test code and say what happened. This never uses the checker."""
        with self._lock:
            if refused := self._refuse(code):
                return refused
            if not 1 <= seconds <= config.MAX_RUN_SECONDS:
                return self._result(INVALID, "seconds must be a number from 1 to "
                                             f"{config.MAX_RUN_SECONDS}.")
            checked, run = self._run(code, seconds)
            if run is None:
                outcome = SYNTAX if checked.status == safety.SYNTAX else BLOCKED
                return self._result(outcome, checked.message)
            if run.status == runner.HARNESS_ERROR or not run.board_ready:
                return self._harness_error(run.error if run.status == runner.HARNESS_ERROR
                                           else BOARD_STUCK)
            outcome = {runner.OK: FINISHED, runner.ERROR: ERROR, runner.TIMEOUT: TIMEOUT}
            return self._result(outcome[run.status], _describe(run, seconds))

    def submit(self, code: str) -> ToolResult:
        """Run the final code and grade it with the task's checker."""
        with self._lock:
            if refused := self._refuse(code):
                return refused
            checked, run = self._run(code, self._task.timeout)
            outcome, feedback = judge(self._task, checked, run)
            if outcome == HARNESS_ERROR:
                return self._harness_error(feedback)
            if run is not None and not run.board_ready and outcome != PASS:
                return self._harness_error(BOARD_STUCK)

            self._submissions_left -= 1
            if outcome == PASS:
                self._over = True
            return self._result(outcome, feedback)

    def _refuse(self, code: str) -> ToolResult | None:
        """Refuse a request that can't be used. Return None if it's fine."""
        if self._over:
            return self._result(RUN_OVER, "This run is over. No more tools can be used.")
        if not code.strip():
            return self._result(INVALID, "code is empty.")
        return None

    def _run(self, code: str, seconds: float):
        checked, run = run_safely(code, seconds, self._task.watch_led)
        if run is not None:  # blocked code never reaches the board, so it isn't counted
            self._board_runs_left -= 1
        return checked, run

    def _harness_error(self, message: str) -> ToolResult:
        # Not the model's fault, so this doesn't use a submission.
        self._over = True
        return self._result(HARNESS_ERROR, message)

    def _result(self, outcome: str, message: str) -> ToolResult:
        # submit needs a board run, so the run is over when either limit reaches 0.
        if self._board_runs_left == 0 or self._submissions_left == 0:
            self._over = True
        return ToolResult(outcome, shorten(message), self._board_runs_left,
                          self._submissions_left, self._over)


def _describe(run: RunResult, seconds: float) -> str:
    """Say what happened. After a crash, the output includes the board's error."""
    parts = []
    if run.status == runner.TIMEOUT:
        parts.append(f"TIMEOUT: the program was still running after {seconds:g} s.")
    parts.append("Output:\n" + ("\n".join(line.text for line in run.lines) or "(none)"))
    if note := led_note(run):
        parts.append(f"\n{note}")
    return "\n".join(parts)
