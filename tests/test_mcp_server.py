"""MCP server tests. They start the real server, but use a port that doesn't exist."""

import asyncio
import unittest
from unittest.mock import patch

from harness import config
from harness.mcp_client import connect

PRINT = "print('hello')"


class McpServerTest(unittest.TestCase):
    def setUp(self):
        change = patch.object(config, "PORT", "/dev/does-not-exist")
        change.start()
        self.addCleanup(change.stop)

    def test_offers_only_the_two_tools_and_their_inputs(self):
        async def check():
            async with connect(1) as session:
                return (await session.list_tools()).tools

        found = {tool.name: set(tool.inputSchema["properties"]) for tool in asyncio.run(check())}
        self.assertEqual(found, {"run_on_board": {"code", "seconds"}, "submit": {"code"}})

    def test_tool_calls_use_the_safety_filter_and_keep_the_limits(self):
        async def check():
            async with connect(1) as session:
                calls = (("run_on_board", {"code": "import os", "seconds": 5}),
                         ("submit", {"code": "import os"}),
                         ("submit", {"code": PRINT}),
                         ("run_on_board", {"code": PRINT, "seconds": 5}))
                return [(await session.call_tool(*call)).structuredContent for call in calls]

        results = asyncio.run(check())
        self.assertEqual([r["outcome"] for r in results],
                         ["blocked", "blocked", "harness_error", "run_over"])
        self.assertEqual([r["board_runs_left"] for r in results], [10, 10, 9, 9])
        self.assertEqual([r["submissions_left"] for r in results], [5, 4, 4, 4])
        self.assertEqual([r["run_over"] for r in results], [False, False, True, True])


if __name__ == "__main__":
    unittest.main()
