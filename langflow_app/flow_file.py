"""Gets a flow ready to commit, checks it, and gets it ready to run with LFX.

An exported flow can include your account details and the full path to the project.
The saved copy uses PLACEHOLDER instead of the path. run_flow.py puts the real path
back in a temporary copy, so nothing private goes into Git.
"""

import copy
import getpass
import inspect
import json
from pathlib import Path

import mcp_server
from harness import config

PROJECT = Path(__file__).resolve().parent.parent
FLOW = PROJECT / "langflow_app" / "agent_flow.json"
PLACEHOLDER = "{{PROJECT_FOLDER}}"
SERVER_NAME = "esp32-board"

# The blocks in the flow, and the settings they must have.
BLOCKS = {
    "ChatInput": {},
    "ChatOutput": {},
    "CoderModel": {"server_url": "http://127.0.0.1:8080/v1"},
    "Agent": {"n_messages": 0, "max_iterations": 35, "handle_parsing_errors": False,
              "add_current_date_tool": False, "add_calculator_tool": False},
    "MCPTools": {"use_cache": False, "tool_execution_timeout": 180},
}
# From each block, to each block and its input.
CONNECTIONS = {("ChatInput", "Agent", "input_value"), ("CoderModel", "Agent", "model"),
               ("MCPTools", "Agent", "tools"), ("Agent", "ChatOutput", "input_value")}


class FlowError(Exception):
    """The flow can't be used. The message says what to fix."""


def find_blocks(flow: dict) -> dict[str, dict]:
    """Return each block's settings. There must be exactly one of each block."""
    nodes = {n["id"]: n["data"] for n in (flow.get("data") or {}).get("nodes", [])
             if n.get("type") != "noteNode"}  # notes don't do anything
    kinds = {node_id: _kind(data) for node_id, data in nodes.items()}
    if sorted(kinds.values()) != sorted(BLOCKS):
        raise FlowError(f"The flow must have exactly these blocks: {', '.join(BLOCKS)}. "
                        f"It has: {', '.join(sorted(kinds.values())) or 'none'}.")
    found = [(kinds.get(e["source"]), kinds.get(e["target"]),
              e["data"]["targetHandle"]["fieldName"]) for e in flow["data"]["edges"]]
    if sorted(found, key=str) != sorted(CONNECTIONS):
        raise FlowError("The connections between the blocks aren't right.")
    return {kinds[node_id]: data["node"]["template"] for node_id, data in nodes.items()}


def _kind(data: dict) -> str:
    # Langflow can use different names for these two blocks. For example, MCP Tools can
    # be "MCP" or "MCPTools". Each one has a setting that no other block has.
    settings = data["node"]["template"]
    if "project_folder" in settings:
        return "CoderModel"
    if "mcp_server" in settings:
        return "MCPTools"
    return data["type"]


def clean(exported: dict) -> dict:
    """Return a copy of an exported flow that's safe to commit."""
    # Only keep what LFX needs. This leaves out details such as the Langflow user's ID.
    flow = copy.deepcopy({key: exported[key] for key in ("name", "description", "data",
                                                          "last_tested_version")
                          if key in exported})
    blocks = find_blocks(flow)
    blocks["CoderModel"]["project_folder"].update(value=PLACEHOLDER, load_from_db=False)
    # An exported flow can leave out mcp_server.py, because Langflow gets the full
    # command from its database. LFX can't do that, so always save the full command.
    blocks["MCPTools"]["mcp_server"]["value"] = {
        "name": SERVER_NAME,
        "config": {"command": f"{PLACEHOLDER}/esp-venv/bin/python",
                   "args": [f"{PLACEHOLDER}/mcp_server.py"]},
    }
    for settings in blocks.values():
        for field in settings.values():
            if isinstance(field, dict) and field.get("password"):
                field.update(value="", load_from_db=False)

    text = json.dumps(flow, indent=2, ensure_ascii=False)
    # Replace both ways to write the project path: /Users/... and ~/...
    text = text.replace(str(PROJECT), PLACEHOLDER)
    if PROJECT.is_relative_to(Path.home()):
        text = text.replace(f"~/{PROJECT.relative_to(Path.home())}", PLACEHOLDER)
    for private in (str(Path.home()), getpass.getuser()):
        if private.lower() in text.lower():
            raise FlowError("The flow still has your username or home folder in it, so it "
                            "wasn't saved. Ask Claude to check it.")
    return json.loads(text)


def check(flow: dict) -> None:
    """Make sure the flow matches the project. Raise FlowError if anything is different."""
    blocks = find_blocks(flow)
    problems = []

    if blocks["CoderModel"]["code"]["value"].strip() != _read("langflow_app/coder_model.py"):
        problems.append("Coder Model's code is old. Paste in the new code.")
    if str(blocks["Agent"]["system_prompt"]["value"]).strip() != _read("agent/AGENTS.md"):
        problems.append("The Agent's instructions don't match agent/AGENTS.md.")
    for kind, settings in BLOCKS.items():
        for name, expected in settings.items():
            value = blocks[kind].get(name, {}).get("value")
            # In Python, False == 0, so also check that both are True or False values.
            if value != expected or isinstance(value, bool) != isinstance(expected, bool):
                problems.append(f"{kind}: {name} is {value!r}, but it must be {expected!r}.")

    # Langflow uses these saved details instead of the server's. If there are none,
    # it gets them from the server.
    saved = (blocks["MCPTools"].get("tools_metadata") or {}).get("value") or []
    if saved:
        expected = {tool.__name__: inspect.cleandoc(tool.__doc__)
                    for tool in (mcp_server.run_on_board, mcp_server.submit,
                                 mcp_server.search_docs, mcp_server.load_skill)}
        found = {tool["name"]: inspect.cleandoc(tool["description"]) for tool in saved
                 if tool.get("status", True)}
        if found != expected:
            problems.append("MCP Tools has the wrong tools or old descriptions. Click its "
                            "refresh button (two circular arrows).")
    if problems:
        raise FlowError("\n".join(["The flow doesn't match the project:",
                                   *(f"- {problem}" for problem in problems),
                                   "Fix this in Langflow, save the flow, then export it and "
                                   "run save_flow.py again."]))


def fill_in(flow: dict, server_env: dict[str, str], server_url: str | None = None) -> dict:
    """Return a copy with the real project path. It's private, so never commit it."""
    path = json.dumps(str(PROJECT), ensure_ascii=False)[1:-1]  # safe inside JSON text
    flow = json.loads(json.dumps(flow, ensure_ascii=False).replace(PLACEHOLDER, path))
    blocks = find_blocks(flow)
    blocks["MCPTools"]["mcp_server"]["value"]["config"]["env"] = server_env
    if server_url:
        blocks["CoderModel"]["server_url"]["value"] = server_url
    return flow


def load(path: Path | None = None) -> dict:
    """Read a flow file. If no path is given, read the saved flow."""
    path = path or FLOW
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise FlowError(f"{path.name} doesn't exist. Export the flow, then run "
                        "save_flow.py.") from e
    except json.JSONDecodeError as e:
        raise FlowError(f"{path.name} isn't a valid flow: {e}") from e


def server_settings() -> dict[str, str]:
    """Settings the MCP server doesn't get by itself."""
    return {"ESP32_PORT": config.PORT, "ESP32_RUNS_DIR": str(config.RUNS_DIR)}


def _read(name: str) -> str:
    return (PROJECT / name).read_text(encoding="utf-8").strip()
