"""Helpers for tests that need a run. They use a temporary folder, not the real runs."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from harness import config, runfile

DETAILS = {"finish_reason": "stop", "prompt_tokens": 10, "completion_tokens": 5,
           "seconds": 0.5}
TASK = SimpleNamespace(id=1, name="hello", timeout=10,
                       prompt='Print "hello" 5 times, 1 second apart.')


class RunTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        change = patch.object(config, "RUNS_DIR", Path(folder.name) / "runs")
        change.start()
        self.addCleanup(change.stop)
        self.reset_board = Mock()

    def start(self, task=TASK, model=config.MODEL_FILE, recovery=True, setup="A"):
        self.run_file = runfile.create_run(task, 42, model, self.reset_board, recovery, setup)
        return self.run_file

    def save(self, tool, **arguments):
        """Save a valid request the way Coder Model does, and return its ID."""
        number = self.run_file.save_prompt([{"role": "user", "content": "x"}])
        return self.run_file.save_valid_reply(number, "reply", DETAILS, tool, arguments)

    def save_invalid(self, is_submission=False):
        number = self.run_file.save_prompt([{"role": "user", "content": "x"}])
        self.run_file.save_invalid_reply(number, "bad reply", DETAILS, "a problem",
                                         is_submission)

    def used(self):
        used = self.run_file.read()["used"]
        return used["tool_requests"], used["board_runs"], used["submissions"]

    def ended(self):
        data = self.run_file.read()
        return data["result"], data["ended_by"]
