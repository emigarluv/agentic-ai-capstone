"""Runs code on the ESP32. This is the only file that runs code on the board.

Code is sent over USB and runs from RAM, so the runner never saves files on the
board. Every run has a time limit, and every run ends with a board reset.

This file does not decide whether code is safe. The safety filter must check
the model's code before it gets here.
"""

import secrets
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import serial

from harness import config

# How a run can end.
OK = "ok"                        # the code finished
ERROR = "error"                  # the code raised an error on the board
TIMEOUT = "timeout"              # the code was still running at the time limit
HARNESS_ERROR = "harness_error"  # USB, port, or mpremote problem; not the code's fault

# How the board was reset after a run.
SOFT_RESET = "soft_reset"
HARD_RESET = "hard_reset"
FAILED = "failed"                # a person needs to check the board


@dataclass
class OutputLine:
    t: float   # seconds since the board was ready, timed on the Mac
    text: str


@dataclass
class LedReading:
    ms: int     # milliseconds since the spy started, timed on the board
    value: int  # 1 = on, 0 = off


@dataclass
class ScreenReading:
    ms: int            # milliseconds since the spy started, timed on the board
    texts: list[list]  # the text the screen should show, such as ["HELLO", x, y]


@dataclass
class RunResult:
    status: str
    lines: list[OutputLine] = field(default_factory=list)
    error: str = ""        # board traceback, or details of a harness problem
    duration: float = 0.0  # seconds from board ready to the end of the run
    recovery: str = FAILED

    # Filled in by wrapper.py after the run, if the pin spy was used.
    led: list[LedReading] = field(default_factory=list)
    led_problem: str = ""  # why the readings can't be trusted

    # Filled in the same way, if the screen spy was used.
    screens: list[ScreenReading] = field(default_factory=list)
    screen_problem: str = ""

    @property
    def board_ready(self) -> bool:
        """True if the board answered after its reset, so it can run again."""
        return self.recovery != FAILED


def run_code(code: str, timeout: float) -> RunResult:
    """Run code on the board for at most `timeout` seconds, then reset the board."""
    try:
        result = _execute(code, timeout)
    except BaseException:
        # Includes Ctrl-C on the Mac. Never leave code running on the board.
        recover_board()
        raise
    result.recovery = recover_board()
    return result


def recover_board() -> str:
    """Reset the board and check that it answers. Returns the reset that worked."""
    if _soft_reset_and_check():
        return SOFT_RESET
    # Code that catches Ctrl-C can block a soft reset, so restart the whole chip.
    if hard_reset() and _soft_reset_and_check():
        return HARD_RESET
    return FAILED


def hard_reset() -> bool:
    """Restart the chip over USB, like pressing EN. This does not write to flash.

    Returns False if the port can't be opened. True only means the signal was
    sent, so the caller still has to check that the board answers.
    """
    port = serial.Serial()
    port.port = config.PORT
    port.baudrate = 115200
    port.exclusive = True
    port.dtr = False  # keep GPIO 0 high so the chip boots normally, not into flashing mode
    port.rts = False
    try:
        port.open()
        try:
            port.rts = True   # EN low: the chip is held in reset
            time.sleep(0.1)
            port.rts = False  # EN high: the chip starts again
        finally:
            port.close()
    except OSError:  # includes serial.SerialException
        return False
    time.sleep(config.BOOT_WAIT)
    return True


def _mpremote(*args: str) -> list[str]:
    # Use the mpremote installed with this Python, wherever the command is run from.
    return [sys.executable, "-m", "mpremote", "connect", config.PORT, *args]


def _execute(code: str, timeout: float) -> RunResult:
    # The board prints this line just before the code is sent. If it never
    # arrives, the code never started, so the problem is not the code's fault.
    ready_line = f"READY-{secrets.token_hex(4)}"

    with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryFile() as stderr:
        script = Path(folder) / "attempt.py"
        script.write_text(code, encoding="utf-8")

        proc = subprocess.Popen(
            _mpremote("soft-reset", "+", "exec", f"print('{ready_line}')",
                      "+", "run", str(script)),
            stdin=subprocess.DEVNULL,  # don't read messages meant for the MCP server
            stdout=subprocess.PIPE,
            stderr=stderr,
            start_new_session=True,  # Ctrl-C goes to the harness, which then cleans up
        )
        reader = _Reader(proc.stdout, ready_line)
        reader.start()
        timed_out = False
        try:
            # Stops waiting when the board is ready or mpremote has exited.
            reader.ready_or_ended.wait(config.CONNECT_TIMEOUT)
            if reader.ready_at is not None:
                deadline = reader.ready_at + timeout
                try:
                    proc.wait(max(0, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    timed_out = True
        finally:
            # This stops mpremote on the Mac, not the code on the board.
            # recover_board() does that next.
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            ended_at = time.monotonic()
            reader.join(timeout=2)
            proc.stdout.close()

        stderr.seek(0)
        host_error = stderr.read().decode("utf-8", errors="replace").strip()

    if reader.ready_at is None:
        details = host_error or f"The board wasn't ready within {config.CONNECT_TIMEOUT} s."
        return RunResult(HARNESS_ERROR, error=details)

    result = RunResult(OK, lines=reader.lines, duration=ended_at - reader.ready_at)
    if timed_out:
        result.status = TIMEOUT
    elif host_error:
        # mpremote itself failed, for example because USB was unplugged mid-run.
        result.status = HARNESS_ERROR
        result.error = host_error
    elif proc.returncode != 0:
        # mpremote prints the board's traceback after the code's normal output.
        output = "\n".join(line.text for line in reader.lines)
        start = output.rfind("Traceback (most recent call last):")
        if start >= 0:
            result.status = ERROR
            result.error = output[start:]
        else:
            result.status = HARNESS_ERROR
            result.error = f"mpremote exited with code {proc.returncode} and no traceback."
    return result


def _soft_reset_and_check() -> bool:
    """Soft-reset the board, turn the LED off, and check that it answers."""
    reply = f"ALIVE-{secrets.token_hex(4)}"
    # A soft reset may leave the LED on. Making the pin an input turns it off
    # and stops one run's pin setup from helping the next run pass.
    cleanup = (
        "from machine import Pin\n"
        f"Pin({config.LED_PIN}, Pin.IN)\n"
        f"print('{reply}')"
    )
    try:
        done = subprocess.run(
            _mpremote("soft-reset", "+", "exec", cleanup),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=config.RESET_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0 and reply.encode() in done.stdout.splitlines()


class _Reader(threading.Thread):
    """Saves each output line and when it arrived, while the code is running.

    The times let a checker tell "5 lines, 1 second apart" from "5 lines at once".
    """

    def __init__(self, stream, ready_line: str):
        super().__init__(daemon=True)
        self._stream = stream
        self._ready_line = ready_line
        self.ready_at: float | None = None
        self.ready_or_ended = threading.Event()
        self.lines: list[OutputLine] = []

    def run(self):
        try:
            for raw in self._stream:
                now = time.monotonic()
                text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if self.ready_at is not None:
                    self.lines.append(OutputLine(now - self.ready_at, text))
                elif text == self._ready_line:
                    self.ready_at = now
                    self.ready_or_ended.set()
        finally:
            self.ready_or_ended.set()
