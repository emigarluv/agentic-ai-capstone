"""A practice MCP server for checks 1 and 2 in step 3. It can't use the board.

Those checks are done. This doesn't use the run file, so Coder Model can't use it
anymore.

Langflow starts it. Don't print anything here. Standard output only carries MCP
messages.
"""

import secrets

from mcp.server.fastmcp import FastMCP

server = FastMCP("practice", log_level="WARNING")


@server.tool()
def practice(text: str) -> str:
    """Return the text and a new code. The code is different every time."""
    # Nobody can guess the code. If it's in the final reply, the tool really ran.
    return f"Received: {text}\nCode: {secrets.token_hex(4)}"


if __name__ == "__main__":
    server.run(transport="stdio")
