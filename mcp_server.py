"""The MCP server. It offers the board tools for the active run over stdio.

Langflow starts it, and it doesn't need any options:

    esp-venv/bin/python mcp_server.py

It checks which run is active for every request, so it doesn't need to restart
between runs. Use start_run.py to start a run.

Don't print anything here. Standard output only carries MCP messages.
"""

import signal
import sys
from typing import Any

from mcp.server.fastmcp import FastMCP

from harness import tools

# The Agent sees each tool's name, inputs, and description. Coder Model adds
# request_id itself and never shows it to 7B.
server = FastMCP("esp32-board", log_level="WARNING")


@server.tool()
def run_on_board(request_id: str, code: str, seconds: float) -> dict[str, Any]:
    """Run MicroPython test code on the ESP32 for 1 to 15 seconds.

    Returns what the code printed, any error, and what the LED did if the
    task uses the LED. This doesn't grade the code.
    """
    return tools.run_on_board(request_id, code, seconds)


@server.tool()
def submit(request_id: str, code: str) -> dict[str, Any]:
    """Run the final MicroPython code on the ESP32 and grade it.

    Returns pass, or feedback about what happened. Send the whole program.
    """
    return tools.submit(request_id, code)


def main() -> None:
    if len(sys.argv) > 1:
        # Older settings chose a task here. Stop so nobody thinks that still works.
        sys.exit("mcp_server.py doesn't use options now. Use start_run.py to choose a task.")

    # If Langflow stops the server during a board run, this lets the runner reset
    # the board instead of leaving the code running.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
