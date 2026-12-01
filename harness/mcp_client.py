"""Starts the MCP server and connects to it.

Our tests use this. During agent runs, Langflow starts the server instead.
"""

import sys
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from harness import config

SERVER = Path(__file__).resolve().parent.parent / "mcp_server.py"


@asynccontextmanager
async def connect():
    """Start a server, and stop it when we're done."""
    server = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER)],
        # The server doesn't get these settings by itself.
        env={"ESP32_PORT": config.PORT, "ESP32_RUNS_DIR": str(config.RUNS_DIR)},
    )
    async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        yield session
