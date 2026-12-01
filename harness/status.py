"""Shows the run's progress on the screen: the task, submissions, and latest result.

Only run_flow.py uses this. It reads the run file and sends our own program, so the
model can't control the display. If the display has a problem, the run continues
without it, and the result stays the same.
"""

import time

from harness import config, runfile, runner
from harness.wrapper import BOARD, SCREEN_DRIVER

PROGRAM = (BOARD / "status_display.py").read_text()
WATCH_TIME = 3  # seconds to leave the model's picture on the screen before replacing it


def describe(data: dict) -> list[str]:
    """Return the lines to show. The screen fits up to 16 characters on each line."""
    results = [r["result"]["outcome"] for r in _programs(data)]
    return [
        f"Task {data['task']}  Setup {data['setup']}",
        f"Submissions: {data['used']['submissions']}/{data['limits']['submissions']}",
        "Latest result:",
        results[-1] if results else "none yet",
        "SYSTEM PROBLEM" if data["result"] == runfile.HARNESS_ERROR else data["result"].upper(),
    ]


def _programs(data: dict) -> list[dict]:
    return [r for r in data["requests"]
            if r["status"] == runfile.FINISHED and "code" in r["arguments"]]


class StatusDisplay:
    def __init__(self, run: runfile.Run):
        self.run = run
        self.lines: list[str] = []
        self.pictures = 0  # how many programs may have changed the screen
        self.problem = ""

    def update(self, wait: bool = False) -> None:
        """Update the screen if something changed. Skip it for now if the board is busy."""
        if self.problem:
            return
        data = self.run.read()
        lines = describe(data)
        pictures = sum("ssd1306" in r["arguments"]["code"] and not r["rule"]
                       for r in _programs(data))
        if (lines, pictures) == (self.lines, self.pictures):
            return
        try:
            with runfile.hold("board", wait=wait):
                if pictures > self.pictures:
                    time.sleep(WATCH_TIME)
                board = runner.run_code(
                    f"{PROGRAM}\nshow_status({ascii(SCREEN_DRIVER)}, {lines!r}, "
                    f"{config.SCREEN_PINS[0]}, {config.SCREEN_PINS[1]}, {config.SCREEN_SPEED})\n",
                    timeout=5)
        except runfile.Busy:
            return
        self.lines, self.pictures = lines, pictures
        if board.status != runner.OK or not board.board_ready:
            self.problem = (board.error or board.status).strip().split("\n")[-1]
            print(f"The status display stopped working, so the run will continue without "
                  f"it: {self.problem}", flush=True)
