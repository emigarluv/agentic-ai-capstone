"""Starts the MCP server and connects to it.

The harness uses this to send tool requests to the server. The model doesn't
connect to the server itself.
"""

import sys
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from harness import config

SERVER = Path(__file__).resolve().parent.parent / "mcp_server.py"


@asynccontextmanager
async def connect(task_id: int):
    """Start a server for one task, and stop it when we're done."""
    server = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER), str(task_id)],
        env={"ESP32_PORT": config.PORT},  # the server doesn't get this setting by itself
    )
    async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        yield session
