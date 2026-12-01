"""Starts LFX in standalone mode. run_flow.py uses this with Langflow's Python.

Langflow is installed in the same environment as LFX. Because of that, MCP Tools
looks for our server's settings in Langflow's database, but LFX has no Langflow user.
This makes LFX act as if Langflow isn't installed, so it uses the settings saved in
the flow. LFX supports this, and Langflow itself doesn't change.
"""

import sys

sys.modules["langflow"] = None  # any import of langflow now says it isn't installed

from lfx.__main__ import main  # noqa: E402 (this has to come after the line above)

if __name__ == "__main__":
    sys.exit(main())
