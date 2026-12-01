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
    printed output, any error, what the LED did if the task uses the LED, and what
    text the screen showed if the code uses the screen. If the code was blocked or
    invalid, the message says why. The result also shows how many tool requests,
    board runs, and submissions are left.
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


@server.tool()
def search_docs(request_id: str, query: str) -> dict[str, Any]:
    """Search the official MicroPython documents for the ESP32 and for drawing.

    Inputs:
    query: a few words about what you need, such as a module or function name

    Returns up to 3 useful passages. Use this when you aren't sure how something works
    in MicroPython or how to fix an error. It uses a tool request, but not a board run
    or submission. Some features in the documents may be blocked.
    """
    return tools.search_docs(request_id, query)


@server.tool()
def load_skill(request_id: str, name: str) -> dict[str, Any]:
    """Load a short guide for one type of work.

    Inputs:
    name: the guide to load, which must be one of these:
    - gpio-timing: how to control a pin and time what it does
    - memory-safe-loops: how to write loops that end and don't use too much memory
    - oled-display: how to show text and shapes on the screen

    Use this before you write code for that type of work, or if your code keeps
    failing. It uses a tool request, but not a board run or submission.
    """
    return tools.load_skill(request_id, name)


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
