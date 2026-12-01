"""Tests for evaluate.py. They don't use LFX, a model, or the board."""

import contextlib
import io
import json
import sys
from types import SimpleNamespace
from unittest.mock import patch

import evaluate
from harness import config, loop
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

    def rows(self, name):
        return json.loads((self.results / f"{name}.json").read_text())

    def table(self, name):
        return (self.results / f"{name}.md").read_text()

    def test_combines_the_results_of_every_run(self):
        code, _ = self.command("test", "--tasks", "1", "2", "--systems", "A-off", "D",
                               "--seeds", "42", "43")
        rows = self.rows("test")
        self.assertEqual((code, len(rows)), (0, 8))
        self.assertEqual([(r["system"], r["setup"], r["recovery"], r["task"])
                          for r in rows[:4]],
                         [("A-off", "A", False, 1), ("A-off", "A", False, 2),
                          ("D", "D", True, 1), ("D", "D", True, 2)])
        self.assertEqual({r["code"] for r in rows}, {evaluate.code_version()})
        self.assertEqual((rows[0]["repaired"], rows[0]["fixed"], rows[0]["repair_prompts"],
                          rows[0]["first_submission_pass"], rows[0]["submissions"],
                          rows[0]["tools_used"]),
                         (True, True, 0, False, 2, {"submit": 2}))
        self.assertIn("| D | 2 of 2 | 2 of 2 | 4 of 4 | 0 | 4 | 4 |", self.table("test"))

    def test_includes_version_1(self):
        model = SimpleNamespace(name=config.MODEL_FILE, context_size=config.CONTEXT_SIZE)
        result = loop.TaskResult(loop.PASSED, [loop.WRONG_API, loop.PASS], folder="runs/x")
        with patch.object(evaluate, "Model", return_value=model), \
                patch.object(loop, "solve", return_value=result):
            self.assertEqual(self.command("v1", "--tasks", "1", "--systems", "V1")[0], 0)
        self.assertIn("| V1 | 1 of 1 | 1 of 1 | 0 | 1 | 1 |", self.table("v1"))
        self.assertEqual(self.rows("v1")[0]["folder"], "x")

    def test_a_system_problem_stops_it_and_resume_repeats_only_that_run(self):
        self.codes["A", 2] = 2
        options = ("test", "--tasks", "1", "2", "3", "--systems", "A")
        code, output = self.command(*options)
        self.assertEqual(code, 2)
        self.assertIn("STOPPED at run 2 of 3", output)
        self.assertIn("| A | 1 of 1 | not run | 1 of 1 |", self.table("test"))

        self.codes.clear()
        self.assertEqual(self.command(*options)[0], 2)  # this needs --resume
        with patch.object(evaluate, "code_version", return_value="other"):
            self.assertEqual(self.command(*options, "--resume")[0], 2)
        self.assertEqual(self.command(*options, "--resume")[0], 0)
        self.assertEqual([(r["task"], r["result"]) for r in self.rows("test")],
                         [(1, "passed"), (2, "harness_error"), (2, "passed"), (3, "passed")])
        self.assertIn("| A | 1 of 1 | 1 of 1 | 1 of 1 | 3 of 3 |", self.table("test"))
        self.assertIn("**System problems:** 1.", self.table("test"))

    def test_protects_earlier_results_and_the_final_seeds(self):
        self.assertEqual(self.command("x", "--seeds", "42", "201")[0], 2)
        self.assertFalse(self.results.exists())
        self.command("x", "--tasks", "1", "--systems", "A")
        before = self.rows("x")
        self.assertEqual(self.command("x")[0], 2)
        self.assertEqual(self.rows("x"), before)
