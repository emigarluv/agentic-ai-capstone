"""The MCP server. It offers the board tools for one task over stdio.

The harness starts it and chooses the task. For example, this starts task 2:

    esp-venv/bin/python mcp_server.py 2

Don't print anything here. Standard output only carries MCP messages.
"""

import argparse
import signal
import sys
from dataclasses import asdict
from typing import Any

from mcp.server.fastmcp import FastMCP

from harness.tools import BoardTools
from tasks import TASKS


def make_server(tools: BoardTools) -> FastMCP:
    # The model sees each tool's name, inputs, and description.
    server = FastMCP("esp32-board", log_level="WARNING")

    @server.tool()
    def run_on_board(code: str, seconds: float) -> dict[str, Any]:
        """Run MicroPython test code on the ESP32 for 1 to 15 seconds.

        Returns what the code printed, any error, and what the LED did if the
        task uses the LED. This doesn't grade the code.
        """
        return asdict(tools.run_on_board(code, seconds))

    @server.tool()
    def submit(code: str) -> dict[str, Any]:
        """Run the final MicroPython code on the ESP32 and grade it.

        Returns pass, or feedback about what happened. Send the whole program.
        """
        return asdict(tools.submit(code))

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the MCP server for one task.")
    parser.add_argument("task", type=int, choices=sorted(TASKS), help="task number")
    task = TASKS[parser.parse_args().task]

    # If the harness stops the server during a run, this lets the runner reset
    # the board instead of leaving the code running.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    make_server(BoardTools(task)).run(transport="stdio")


if __name__ == "__main__":
    main()
