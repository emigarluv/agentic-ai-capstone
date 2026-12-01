"""MCP server tests. They start the real server, but use a port that doesn't exist."""

import asyncio
import subprocess
import sys
import unittest
from unittest.mock import patch

from harness import config
from harness.mcp_client import SERVER, connect
from tests.run_helpers import RunTest

PRINT = "print('hello')"


class McpServerTest(RunTest):
    def setUp(self):
        super().setUp()
        change = patch.object(config, "PORT", "/dev/does-not-exist")
        change.start()
        self.addCleanup(change.stop)

    def use(self, *calls):
        """Use one server for these calls, then stop it."""
        async def run():
            async with connect() as session:
                return [(await session.call_tool(tool, inputs)).structuredContent
                        for tool, inputs in calls]
        return asyncio.run(run())

    def request(self, tool, **inputs):
        return tool, {"request_id": self.save(tool, **inputs), **inputs}

    def test_offers_only_the_four_tools_and_their_inputs(self):
        async def check():
            async with connect() as session:
                return (await session.list_tools()).tools

        found = {tool.name: set(tool.inputSchema["required"]) for tool in asyncio.run(check())}
        self.assertEqual(found, {"run_on_board": {"request_id", "code", "seconds"},
                                 "submit": {"request_id", "code"},
                                 "search_docs": {"request_id", "query"},
                                 "load_skill": {"request_id", "name"}})

    def test_restarting_the_server_keeps_the_limits_and_results(self):
        self.start()
        first = self.request("submit", code="import os")
        second = self.request("submit", code="import os")
        [a] = self.use(first)
        b, repeated, refused = self.use(
            second, first, ("submit", {"request_id": "made_up", "code": PRINT}))
        self.assertEqual((a["outcome"], a["submissions_left"]), ("blocked", 4))
        self.assertEqual((b["outcome"], b["submissions_left"]), ("blocked", 3))
        self.assertEqual((repeated, refused["outcome"]), (a, "refused"))

    def test_one_server_can_be_used_for_more_than_one_run(self):
        async def check():
            async with connect() as session:
                results = []
                for _ in range(2):
                    self.start()
                    call = self.request("submit", code="import os")
                    results.append((await session.call_tool(*call)).structuredContent)
                return results

        self.assertEqual([r["submissions_left"] for r in asyncio.run(check())], [4, 4])

    def test_a_usb_problem_ends_the_run(self):
        self.start()
        call = self.request("run_on_board", code=PRINT, seconds=5)
        later = self.request("submit", code=PRINT)
        result, after = self.use(call, later)
        self.assertEqual((result["outcome"], result["run_over"]), ("harness_error", True))
        self.assertEqual(after["outcome"], "run_over")
        self.assertEqual(self.ended(), ("harness_error", "system_problem"))

    def test_old_settings_that_choose_a_task_are_rejected(self):
        done = subprocess.run([sys.executable, str(SERVER), "1"], capture_output=True,
                              text=True, timeout=30)
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertIn("start_run.py", done.stderr)


if __name__ == "__main__":
    unittest.main()
