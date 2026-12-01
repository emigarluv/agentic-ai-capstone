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
    """Test MicroPython code on the ESP32. This doesn't grade the code.

    Inputs:
    code: the whole program to run
    seconds: the time limit, from 1 to 15. The program stops if it reaches the limit.

    Returns the outcome, which is finished, error, timeout, syntax, blocked, or
    invalid. Finished means the code ran, not that it's correct. The message has the
    printed output, any error, and what the LED did if the task uses the LED. If the
    code was blocked or invalid, the message says why. The result also shows how many
    tool requests, board runs, and submissions are left.
    """
    return tools.run_on_board(request_id, code, seconds)


@server.tool()
def submit(request_id: str, code: str) -> dict[str, Any]:
    """Submit your final MicroPython code. It runs on the ESP32 and is graded.

    Inputs:
    code: the whole program to grade

    Each task has its own time limit. If the outcome is pass, the task is complete and
    the run is over. Any other outcome means the code didn't pass, and the message says
    what happened. If the run isn't over, you can send another submission. The result
    also shows how many tool requests, board runs, and submissions are left.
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
