"""Tests for evaluate.py. They don't use LFX, a model, or the board."""

import contextlib
import io
import json
import sys
from unittest.mock import patch

import evaluate
from harness import config
from tests.run_helpers import RunTest


class EvaluateTest(RunTest):
    def setUp(self):
        super().setUp()
        self.results = config.RUNS_DIR.parent / "results"
        self.codes = {}  # the exit code for a run, if it isn't 0

    def run_once(self, task, seed, setup, recovery):
        """Make a run that fails its first submission, then passes its second."""
        self.start(setup=setup, recovery=recovery)
        with self.run_file.change() as data:
            data["task"] = task
        code = self.codes.get((setup, task), 0)
        if code == 2:
            self.run_file.stop("USB problem")
            return 2, self.run_file
        for outcome in ("wrong_behavior", "pass"):
            request_id = self.save("submit", code=outcome)
            self.run_file.start_request(request_id, "submit", {"code": outcome})
            self.run_file.finish_request(request_id, outcome, "", board_runs=1, submissions=1)
        return code, self.run_file

    def command(self, *options):
        with patch.object(evaluate, "RESULTS", self.results), \
                patch.object(evaluate.run_flow, "run_once", self.run_once), \
                patch.object(sys, "argv", ["evaluate.py", *options]), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            return evaluate.main(), output.getvalue()

    def test_combines_the_results_of_every_run(self):
        code, _ = self.command("test", "--tasks", "1", "2", "--setups", "A", "D")
        rows = json.loads((self.results / "test.json").read_text())
        self.assertEqual((code, [(r["setup"], r["task"]) for r in rows]),
                         (0, [("A", 1), ("A", 2), ("D", 1), ("D", 2)]))
        self.assertEqual((rows[0]["repaired"], rows[0]["first_submission_pass"],
                          rows[0]["submissions"], rows[0]["tools_used"]),
                         (True, False, 2, {"submit": 2}))
        self.assertIn("| D | on | passed | passed | 2 of 2 | 0 | 2 |",
                      (self.results / "test.md").read_text())

    def test_a_system_problem_stops_it_and_keeps_the_finished_runs(self):
        self.codes["A", 2] = 2
        code, output = self.command("test", "--setups", "A")
        self.assertEqual(code, 2)
        self.assertIn("STOPPED at run 2 of 4", output)
        self.assertIn("| A | on | passed | harness_error | 1 of 1 |",
                      (self.results / "test.md").read_text())

    def test_protects_earlier_results_and_the_final_seeds(self):
        self.assertEqual(self.command("x", "--seeds", "42", "201")[0], 2)
        self.assertFalse(self.results.exists())
        self.command("x", "--tasks", "1", "--setups", "A")
        before = (self.results / "x.json").read_text()
        self.assertEqual(self.command("x")[0], 2)
        self.assertEqual((self.results / "x.json").read_text(), before)
