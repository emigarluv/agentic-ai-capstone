"""Tests for the start_run.py command. They don't use the board."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

from harness import config, runfile
from tests.run_helpers import TASK, RunTest

PROJECT = Path(__file__).resolve().parent.parent


class StartRunCommandTest(RunTest):
    def command(self, *options):
        done = subprocess.run(
            [sys.executable, "start_run.py", *options], cwd=PROJECT, capture_output=True,
            text=True, timeout=30, env={**os.environ, "ESP32_RUNS_DIR": str(config.RUNS_DIR)})
        self.run_file = runfile.active_run()
        return done.returncode, done.stdout

    def test_starts_a_run_and_shows_what_to_send(self):
        code, output = self.command("1")
        self.assertEqual(code, 0)
        self.assertTrue(output.endswith(f"\n\n{TASK.prompt}\n"))
        self.assertIn(f"Task 1, seed 42, model: {config.MODEL_FILE}", output)
        self.assertEqual(self.run_file.read()["task"], 1)
        self.assertNotIn("Closed", output)

        self.command("2", "--prepared", "--seed", "7")
        data = self.run_file.read()
        self.assertEqual((data["task"], data["kind"], data["seed"]), (2, "practice", 7))

    def test_records_a_run_that_stopped_early_as_a_system_problem(self):
        self.command("1")
        old = self.run_file
        self.save("submit", code="x")  # then the Agent stops with an error
        code, output = self.command("1")
        self.assertEqual((code, old.read()["result"]), (0, "harness_error"))
        self.assertIn(f"Closed {old.folder.name}: harness_error", output)
        self.assertNotEqual(self.run_file.folder, old.folder)

    def test_does_not_replace_a_run_that_is_still_going(self):
        self.command("1")
        old = self.run_file
        with runfile.hold("turn"):
            code, output = self.command("1")
        self.assertEqual((code, self.run_file.folder), (2, old.folder))
        self.assertIn("still going", output)

    def test_only_accepts_real_tasks(self):
        self.assertEqual(self.command("99")[0], 2)
        self.assertIsNone(self.run_file)


if __name__ == "__main__":
    unittest.main()
