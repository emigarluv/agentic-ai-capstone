"""Run file tests. Some use separate programs, because the real ones are separate too."""

import json
import os
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path

from harness import config, runfile
from harness.runfile import Busy, Run, RunError
from tests.run_helpers import TASK, RunTest

PROJECT = Path(__file__).resolve().parent.parent
PROMPT = TASK.prompt


def start_program(code, *args, **kwargs):
    """Start another Python program that uses the same runs folder."""
    return subprocess.Popen(
        [sys.executable, "-c", textwrap.dedent(code), *map(str, args)], cwd=PROJECT,
        env={**os.environ, "ESP32_RUNS_DIR": str(config.RUNS_DIR)},
        stdout=subprocess.PIPE, text=True, **kwargs)


class StartRunTest(RunTest):
    def test_the_run_file_has_everything_the_run_needs(self):
        data = self.start().read()
        self.assertEqual(
            {key: data[key] for key in ("kind", "task", "prompt", "timeout", "model", "seed",
                                        "temperature", "max_tokens", "context_size", "limits",
                                        "result")},
            {"kind": "agent", "task": 1, "prompt": PROMPT, "timeout": 10,
             "model": "qwen2.5-coder-7b-instruct-q4_k_m.gguf", "seed": 42,
             "temperature": 0.2, "max_tokens": 1024, "context_size": config.CONTEXT_SIZE,
             "limits": {"tool_requests": 15, "board_runs": 10, "submissions": 5},
             "result": "running"})
        self.assertEqual(runfile.active_run().folder, self.run_file.folder)
        self.assertTrue(self.run_file.folder.name.endswith("_agent_task01_seed42"))

    def test_practice_runs_are_kept_separate(self):
        run = self.start(model=config.PRACTICE_MODEL)
        self.assertIn("_practice_", run.folder.name)
        self.assertEqual((run.read()["kind"], run.read()["model"]),
                         ("practice", "prepared-replies"))

    def test_a_new_run_starts_with_new_limits(self):
        old = self.start()
        self.save("submit", code="x")
        self.save_invalid(is_submission=True)
        self.assertEqual(self.used(), (2, 0, 1))
        new = self.start()
        self.assertEqual(self.used(), (0, 0, 0))
        self.assertNotEqual(old.folder, new.folder)
        self.assertEqual(runfile.active_run().folder, new.folder)

    def test_a_run_that_stopped_early_is_a_system_problem(self):
        old = self.start()
        self.save("submit", code="x")
        self.start()
        data = old.read()
        self.assertEqual((data["result"], data["ended_by"]),
                         ("harness_error", "system_problem"))
        self.assertIn("Agent stopped", data["error"])
        self.reset_board.assert_not_called()

    def test_the_board_is_reset_if_a_run_stopped_during_a_board_run(self):
        self.start()
        request_id = self.save("submit", code="x")
        self.run_file.start_request(request_id, "submit", {"code": "x"})
        runfile.close_active_run(self.reset_board)
        self.assertEqual(self.ended()[0], "harness_error")
        self.reset_board.assert_called_once()

    def test_a_run_that_was_never_used_is_not_a_system_problem(self):
        old = self.start()
        self.start()
        self.assertEqual(old.read()["result"], "unused")

    def test_finished_runs_do_not_change(self):
        old = self.start()
        request_id = self.save("submit", code="x")
        old.start_request(request_id, "submit", {"code": "x"})
        old.finish_request(request_id, "pass", "PASS", submissions=1)
        before = old.read()
        self.start()
        self.assertEqual(old.read(), before)

    def test_no_run_is_active_before_the_first_one(self):
        self.assertIsNone(runfile.active_run())
        runfile.close_active_run(self.reset_board)  # nothing to close

    def test_a_run_that_is_still_going_cannot_be_replaced(self):
        for lock in ("turn", "board"):
            old = self.start()
            with self.subTest(lock), runfile.hold(lock):
                for replace in (self.start, lambda: runfile.close_active_run(print)):
                    with self.assertRaises(Busy):
                        replace()
                self.assertEqual(runfile.active_run().folder, old.folder)
                self.assertEqual(old.read()["result"], "running")


class ChatTest(RunTest):
    def setUp(self):
        super().setUp()
        self.start()

    def test_only_the_active_task_can_be_sent(self):
        self.run_file.check_chat([f"  {PROMPT}\n"], [])
        for messages in (["Blink the LED."], [], [PROMPT, PROMPT], [PROMPT + " Please."]):
            with self.subTest(messages), self.assertRaises(RunError):
                self.run_file.check_chat(messages, [])
        self.assertEqual(self.ended()[0], "running")

    def test_only_one_chat_can_use_a_run(self):
        self.save_invalid()
        with self.assertRaises(RunError):  # a restarted chat, before any valid request
            self.run_file.check_chat([PROMPT], [])

        request_id = self.save("submit", code="x")
        self.run_file.start_request(request_id, "submit", {"code": "x"})
        self.run_file.finish_request(request_id, "blocked", "", submissions=1)
        self.run_file.check_chat([PROMPT], [request_id])
        for ids in ([], ["other"], [request_id, "other"]):
            with self.subTest(ids), self.assertRaises(RunError):
                self.run_file.check_chat([PROMPT], ids)
        self.assertEqual(self.ended()[0], "running")

    def test_a_request_without_a_result_is_a_system_problem(self):
        request_id = self.save("submit", code="x")
        self.run_file.check_chat([PROMPT], [request_id])
        self.assertEqual(self.ended(), ("harness_error", "system_problem"))


class LimitTest(RunTest):
    def setUp(self):
        super().setUp()
        self.start()

    def finish(self, tool="run_on_board", outcome="finished", **counts):
        request_id = self.save(tool, code="x")
        self.run_file.start_request(request_id, tool, {"code": "x"})
        return self.run_file.finish_request(request_id, outcome, "message", **counts)

    def test_invalid_replies_use_tool_requests_and_sometimes_submissions(self):
        self.save_invalid()
        self.assertEqual(self.used(), (1, 0, 0))
        self.save_invalid(is_submission=True)
        self.assertEqual(self.used(), (2, 0, 1))

    def test_15_tool_requests_end_the_run(self):
        for _ in range(14):
            self.save_invalid()
        self.assertEqual(self.ended()[0], "running")
        self.save_invalid()
        self.assertEqual(self.ended(), ("failed", "tool_requests"))
        self.assertEqual(self.run_file.final_message(),
                         "Run over: failed. It reached the limit of 15 tool requests.")

    def test_the_15th_request_still_runs_if_it_is_valid(self):
        for _ in range(14):
            self.save_invalid()
        request_id = self.save("submit", code="x")
        self.assertEqual(self.ended()[0], "running")
        self.assertEqual(
            self.run_file.start_request(request_id, "submit", {"code": "x"})[0], "saved")
        result = self.run_file.finish_request(request_id, "pass", "PASS", board_runs=1,
                                              submissions=1)
        self.assertEqual((result["tool_requests_left"], result["run_over"]), (0, True))
        self.assertEqual(self.run_file.final_message(), "Run over: passed on submission 1.")

    def test_10_board_runs_end_the_run(self):
        results = [self.finish(board_runs=1) for _ in range(10)]
        self.assertEqual([r["run_over"] for r in results], [False] * 9 + [True])
        self.assertEqual(self.ended(), ("failed", "board_runs"))

    def test_5_submissions_end_the_run_even_if_some_were_invalid(self):
        for _ in range(3):
            self.save_invalid(is_submission=True)
        self.assertFalse(self.finish("submit", "blocked", submissions=1)["run_over"])
        self.save_invalid(is_submission=True)
        self.assertEqual(self.ended(), ("failed", "submissions"))

    def test_a_run_only_ends_once(self):
        self.finish("submit", "pass", submissions=1)
        self.run_file.stop("a later problem")
        self.assertEqual(self.ended(), ("passed", "pass"))


class RecoveryTest(RunTest):
    """Stuck recovery, rule 3."""

    def temperatures(self, rules, recovery=True):
        self.start(recovery=recovery)
        used = []
        for rule in rules:
            used.append(self.run_file.next_temperature())
            self.run_file.save_invalid_reply(
                self.run_file.save_prompt([]), "x", {"seconds": 0, "temperature": used[-1]},
                "a problem", False, rule)
        return used

    def test_uses_the_higher_temperature_for_one_reply_at_a_time(self):
        self.assertEqual(self.temperatures([None, 2, 2, 2, 2, 2, None, 2, None]),
                         [0.2, 0.2, 0.2, 0.7, 0.2, 0.7, 0.2, 0.2, 0.2])
        self.assertEqual(self.temperatures([2] * 5, recovery=False), [0.2] * 5)


class SeparateProgramsTest(RunTest):
    def test_no_counts_are_lost_when_programs_save_at_the_same_time(self):
        self.start()
        programs = [start_program("""
            from harness import runfile
            run = runfile.active_run()
            for _ in range(25):
                with run.change() as data:
                    data["used"]["board_runs"] += 1
            """) for _ in range(4)]
        self.assertEqual([p.wait(30) for p in programs], [0] * 4)
        for p in programs:
            p.stdout.close()
        self.assertEqual(self.used()[1], 100)

    def test_only_one_program_can_hold_the_board_lock(self):
        log = config.RUNS_DIR.parent / "log.txt"
        programs = [start_program("""
            import sys, time
            from harness import runfile
            with runfile.hold("board"):
                with open(sys.argv[1], "a") as log:
                    print("start", file=log, flush=True)
                    time.sleep(0.2)
                    print("end", file=log, flush=True)
            """, log) for _ in range(4)]
        self.assertEqual([p.wait(30) for p in programs], [0] * 4)
        for p in programs:
            p.stdout.close()
        self.assertEqual(log.read_text().split(), ["start", "end"] * 4)

    def test_a_crash_releases_the_lock_and_keeps_the_run_file(self):
        self.start()
        program = start_program("""
            import time
            from harness import runfile
            with runfile.hold("board"), runfile.active_run().change() as data:
                data["result"] = "half finished"
                print("ready", flush=True)
                time.sleep(60)
            """)
        self.assertEqual(program.stdout.readline(), "ready\n")
        with self.assertRaises(Busy), runfile.hold("board", wait=False):
            pass
        program.kill()
        program.wait()
        program.stdout.close()
        with runfile.hold("board", wait=False):
            pass
        self.save_invalid()  # the file lock is free too
        self.assertEqual((self.ended()[0], self.used()), ("running", (1, 0, 0)))

    def test_readers_never_see_half_a_file(self):
        self.start()
        program = start_program("""
            from harness import runfile
            run = runfile.active_run()
            for i in range(200):
                with run.change() as data:
                    data["error"] = "x" * (i * 500)
            """)
        while program.poll() is None:
            self.run_file.read()  # this fails if the JSON is cut off
        program.stdout.close()
        self.assertEqual(program.returncode, 0)
        self.assertEqual(list(self.run_file.folder.glob(".*.new")), [])


class ChangeTest(RunTest):
    def test_an_error_partway_through_changes_nothing(self):
        before = self.start().read()
        with self.assertRaises(ZeroDivisionError):
            with self.run_file.change() as data:
                data["used"]["board_runs"] = 99
                1 / 0
        self.assertEqual(Run(self.run_file.folder).read(), before)

    def test_odd_characters_do_not_stop_the_run(self):
        self.start()
        self.save("submit", code="café \U0001f600 \ud800")
        self.run_file.save(1, "code.py", "\ud800 ok")
        saved = self.run_file.read()["requests"][0]["arguments"]["code"]
        self.assertEqual(saved, "café \U0001f600 \ud800")
        prompt = json.loads((self.run_file.folder / "request_01/prompt.json").read_text())
        self.assertEqual(prompt, [{"role": "user", "content": "x"}])


if __name__ == "__main__":
    unittest.main()
