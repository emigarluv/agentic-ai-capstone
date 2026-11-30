"""Runs programs on the simulated ESP32 instead of the real board.

run_code() has the same inputs and result as harness.runner.run_code(), so the
real loop, safety filter, pin spy, and checker can all be used with it.
"""

import subprocess
import sys
from pathlib import Path

from harness import runner
from harness.runner import OutputLine, RunResult

SIMULATOR = Path(__file__).with_name("sim_esp32.py")
SANDBOX = "(version 1)(allow default)(deny network*)(deny file-write*)"
REAL_LIMIT = 10  # real seconds, in case a program is busy without ever sleeping
STATUSES = {0: runner.OK, 1: runner.ERROR, 99: runner.TIMEOUT}


def run_code(program: str, timeout: float) -> RunResult:
    command = ["/usr/bin/sandbox-exec", "-p", SANDBOX,
               sys.executable, "-I", "-B", str(SIMULATOR), str(timeout)]
    try:
        done = subprocess.run(command, input=program, capture_output=True, text=True,
                              timeout=REAL_LIMIT)
    except subprocess.TimeoutExpired:
        return RunResult(runner.TIMEOUT, recovery=runner.SOFT_RESET)
    if done.returncode not in STATUSES:
        raise RuntimeError(f"The simulator stopped with code {done.returncode}: {done.stderr}")

    # The simulator doesn't time printed lines, so don't use it for task 1.
    run = RunResult(STATUSES[done.returncode],
                    [OutputLine(0, text) for text in done.stdout.splitlines()],
                    recovery=runner.SOFT_RESET)
    if run.status == runner.ERROR:
        run.error = done.stdout[done.stdout.rfind("Traceback (most recent"):].rstrip("\n")
    return run
