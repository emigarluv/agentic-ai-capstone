"""Saves the evidence for one run. Each run gets its own folder:

    runs/2026-11-29_170000_task01_seed42/
        run.json          settings and the final result
        attempt_1/
            prompt.json   everything the model was sent
            reply.txt     exactly what it replied
            code.py       the code taken from the reply, if the format was right
            output.txt    what the board printed and when, if the code ran
            led.csv       the pin spy's LED readings, if the task uses the spy
            result.json   the outcome, the feedback, and details of the run
        attempt_2/ ...

Files are saved as each step happens, so a crash doesn't lose earlier evidence.
"""

import json
from datetime import datetime
from pathlib import Path


class RunLog:
    def __init__(self, runs_dir: Path, label: str, info: dict):
        started = datetime.now()
        self.folder = new_folder(runs_dir, f"{started:%Y-%m-%d_%H%M%S}_{label}")
        # If the harness is killed, the result stays "running".
        self._info = {"started": started.isoformat(timespec="seconds"), **info,
                      "result": "running"}
        self.save("run.json", self._info)

    def save(self, name: str, content) -> None:
        """Save text as it is. Save anything else as JSON."""
        path = self.folder / name
        path.parent.mkdir(exist_ok=True)
        if not isinstance(content, str):
            content = json.dumps(content, indent=2, ensure_ascii=False) + "\n"
        # errors="replace" keeps one odd character from stopping the run.
        path.write_text(content, encoding="utf-8", errors="replace", newline="")

    def finish(self, **result) -> None:
        self._info.update(result)
        self.save("run.json", self._info)


def output_text(lines) -> str:
    """What the board printed, with the time of each line."""
    return "".join(f"[{line.t:6.2f} s] {line.text}\n" for line in lines)


def led_csv(readings) -> str:
    return "ms,led\n" + "".join(f"{r.ms},{r.value}\n" for r in readings)


def new_folder(runs_dir: Path, name: str) -> Path:
    """Create a new folder. Never reuse one, so old evidence isn't overwritten."""
    number = 1
    while True:
        folder = runs_dir / (name if number == 1 else f"{name}_{number}")
        try:
            folder.mkdir(parents=True)
            return folder
        except FileExistsError:
            number += 1
