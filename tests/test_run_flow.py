"""Tests for run_flow.py. They use small stand-ins for LFX and don't use the board."""

import contextlib
import io
import sys
import textwrap
import unittest
from pathlib import Path
from subprocess import Popen
from unittest.mock import patch

import run_flow
from harness import config, runfile
from langflow_app import flow_file
from tests.run_helpers import RunTest
from tests.test_flow_file import clean_example

# Each stand-in starts like this. It gets the same command as LFX.
START = """
    import json, os, sys, time
    sys.path.insert(0, {project!r})
    from harness import runfile
    DETAILS = {{"finish_reason": "stop", "prompt_tokens": 1, "completion_tokens": 1,
               "seconds": 0.1}}
    run = runfile.active_run()
    flow = json.load(open(sys.argv[2]))

    def save(tool, **inputs):
        return run.save_valid_reply(run.save_prompt([]), "reply", DETAILS, tool, inputs)

    def finish(request_id, tool, outcome, inputs, **counts):
        run.start_request(request_id, tool, inputs)
        run.finish_request(request_id, outcome, "message", **counts)
"""


class RunFlowTest(RunTest):
    def setUp(self):
        super().setUp()
        self.starter = config.RUNS_DIR.parent / "stand_in.py"
        self.argument_log = config.RUNS_DIR.parent / "arguments.txt"
        changes = {"PYTHON": Path(sys.executable), "STARTER": self.starter,
                   "CLOSE_WAIT": 3, "STOP_WAIT": 2}
        for name, value in changes.items():
            change = patch.object(run_flow, name, value)
            change.start()
            self.addCleanup(change.stop)
        for change in (patch.object(flow_file, "load", side_effect=clean_example),
                       patch.object(run_flow, "StatusDisplay"),
                       patch.object(run_flow.runner, "recover_board",
                                    return_value="soft_reset")):
            self.reset = change.start()
            self.addCleanup(change.stop)

    def run_task(self, code="", options=("1",)):
        self.starter.write_text(
            textwrap.dedent(START).format(project=str(flow_file.PROJECT))
            + textwrap.dedent(code))
        with patch.object(sys, "argv", ["run_flow.py", *options]), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = run_flow.main()
        self.run_file = runfile.active_run()
        return result, output.getvalue()

    def test_a_pass_shows_its_progress(self):
        code, output = self.run_task("""
            run.save_invalid_reply(run.save_prompt([]), "bad", DETAILS, "no request", False)
            a = save("run_on_board", code="x", seconds=5)
            time.sleep(1.5)
            finish(a, "run_on_board", "error", {"code": "x", "seconds": 5}, board_runs=1)
            finish(save("submit", code="x"), "submit", "pass", {"code": "x"},
                   board_runs=1, submissions=1)
            """)
        self.assertEqual(code, 0)
        for line in ("Task 1: Print", "[1] invalid reply: no request", "[2] run_on_board...",
                     "[2] run_on_board: error", "[3] submit: pass",
                     "Run over: passed on submission 1.",
                     "Used: 3 tool requests, 2 board runs, 1 submissions",
                     f"Saved in: runs/{self.run_file.folder.name}"):
            self.assertEqual(output.count(line), 1, line)

    def test_a_limit_is_a_normal_failure(self):
        code, output = self.run_task("""
            for _ in range(15):
                run.save_invalid_reply(run.save_prompt([]), "bad", DETAILS, "x", False)
            """)
        self.assertEqual((code, self.ended()), (1, ("failed", "tool_requests")))
        self.assertIn("limit of 15 tool requests", output)

    def test_an_lfx_error_is_recorded_right_away(self):
        code, output = self.run_task("""
            save("submit", code="x")
            sys.exit("something broke")
            """)
        self.assertEqual((code, self.ended()), (2, ("harness_error", "system_problem")))
        self.assertIn("something broke", output)
        self.reset.assert_not_called()

    def test_the_board_is_reset_if_lfx_stops_during_a_board_run(self):
        self.run_task("""
            request_id = save("submit", code="x")
            run.start_request(request_id, "submit", {"code": "x"})
            os._exit(1)
            """)
        self.assertEqual(self.ended(), ("harness_error", "system_problem"))
        self.reset.assert_called_once()

    def test_stopping_before_the_model_is_asked_leaves_the_run_unused(self):
        code, _ = self.run_task("sys.exit('no server')")
        self.assertEqual((code, self.ended()[0]), (2, "unused"))

    def test_lfx_finishing_without_ending_the_run_is_a_system_problem(self):
        code, _ = self.run_task("save('submit', code='x')")
        self.assertEqual((code, self.ended()[0]), (2, "harness_error"))

    def test_ctrl_c_stops_lfx_and_closes_the_run(self):
        show_progress, processes = run_flow.show_progress, []

        def start(*args, **kwargs):
            processes.append(Popen(*args, **kwargs))
            return processes[-1]

        def press_ctrl_c(run, shown):
            show_progress(run, shown)
            if 1 in shown and processes[0].poll() is None:
                raise KeyboardInterrupt

        with patch.object(run_flow, "show_progress", press_ctrl_c), \
                patch.object(run_flow.subprocess, "Popen", start), \
                self.assertRaises(KeyboardInterrupt):
            self.run_task("save('submit', code='x'); time.sleep(60)")
        self.run_file = runfile.active_run()
        self.assertIsNotNone(processes[0].poll())  # LFX stopped
        self.assertEqual(self.ended()[0], "harness_error")

    def test_gives_lfx_the_task_and_a_private_temporary_flow(self):
        self.run_task(f"""
            blocks = [n["data"]["node"]["template"] for n in flow["data"]["nodes"]
                      if "node" in n["data"]]
            server = next(b["mcp_server"]["value"]["config"] for b in blocks
                          if "mcp_server" in b)
            with open({str(self.argument_log)!r}, "w") as log:
                print(sys.argv[1], sys.argv[3], server["env"]["ESP32_RUNS_DIR"],
                      os.environ["ESP32_RUNS_DIR"], sys.argv[2], sep="\\n", file=log)
            """, ("2", "--seed", "7", "--prepared"))
        command, prompt, server_runs, runs, path = self.argument_log.read_text().splitlines()
        data = self.run_file.read()
        self.assertEqual((command, prompt), ("run", data["prompt"]))
        self.assertEqual({server_runs, runs}, {str(config.RUNS_DIR)})
        self.assertFalse(Path(path).exists())  # it has a private path, so it was deleted
        self.assertEqual((data["task"], data["seed"], data["kind"]), (2, 7, "practice"))

    def test_setup_problems_do_not_create_a_run(self):
        with patch.object(flow_file, "check", side_effect=flow_file.FlowError("old code")):
            code, output = self.run_task()
        self.assertEqual((code, self.run_file), (2, None))
        self.assertIn("old code", output)
        with patch.object(run_flow, "PYTHON", Path("/does/not/exist")):
            self.assertEqual((self.run_task()[0], self.run_file), (2, None))

    def test_does_not_replace_a_run_that_is_still_going(self):
        old = self.start()
        with runfile.hold("turn"):
            code, output = self.run_task()
        self.assertEqual((code, self.run_file.folder), (2, old.folder))
        self.assertIn("still going", output)


if __name__ == "__main__":
    unittest.main()
