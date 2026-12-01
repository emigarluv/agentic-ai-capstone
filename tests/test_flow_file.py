"""Tests for saving, checking, and filling in the flow. They don't need Langflow."""

import contextlib
import copy
import getpass
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import mcp_server
import save_flow
from langflow_app import flow_file
from langflow_app.flow_file import PLACEHOLDER, PROJECT, FlowError, check, clean, fill_in

HOME_PATH = f"~/{PROJECT.relative_to(Path.home())}" if PROJECT.is_relative_to(Path.home()) \
    else str(PROJECT)


def block(kind, **settings):
    return {"id": f"{kind}-abc", "type": "genericNode", "data": {
        "type": kind, "node": {"template": {
            name: {"value": value} for name, value in settings.items()}}}}


def exported_flow():
    """A small flow like one exported from Langflow, including private details."""
    agent = block("Agent", system_prompt=f"\n{flow_file._read('agent/AGENTS.md')}\n\n",
                  **flow_file.BLOCKS["Agent"])
    agent["data"]["node"]["template"]["api_key"] = {
        "value": "sk-secret", "password": True, "load_from_db": True}
    tools = [{"name": tool.__name__, "description": tool.__doc__, "status": True}
             for tool in (mcp_server.run_on_board, mcp_server.submit,
                          mcp_server.search_docs, mcp_server.load_skill)]
    return {
        "name": "ESP32 Agent", "description": "", "user_id": "private-id", "folder_id": "x",
        "data": {
            "nodes": [
                block("ChatInput", input_value=""), block("ChatOutput"), agent,
                block("CustomComponent", project_folder=HOME_PATH,
                      code=flow_file._read("langflow_app/coder_model.py") + "\n",
                      **flow_file.BLOCKS["CoderModel"]),
                # This is how Langflow 1.12.1 really exported it: named "MCP", with no
                # arguments.
                block("MCP", mcp_server={"name": "esp32-board", "config": {
                    "command": f"{PROJECT}/esp-venv/bin/python", "args": []}},
                    tools_metadata=tools, note=f"{PROJECT}/mcp_server.py",
                    **flow_file.BLOCKS["MCPTools"]),
                {"id": "note-1", "type": "noteNode", "data": {"type": "note"}},
            ],
            "edges": [{"source": f"{source}-abc", "target": f"{target}-abc",
                       "data": {"targetHandle": {"fieldName": name}}}
                      for source, target, name in (
                          ("ChatInput", "Agent", "input_value"),
                          ("CustomComponent", "Agent", "model"), ("MCP", "Agent", "tools"),
                          ("Agent", "ChatOutput", "input_value"))],
        },
    }


class CleanTest(unittest.TestCase):
    def test_leaves_out_everything_private(self):
        exported = exported_flow()
        before = copy.deepcopy(exported)
        flow = clean(exported)
        text = json.dumps(flow)
        for private in (str(Path.home()), getpass.getuser(), HOME_PATH, "sk-secret",
                        "private-id", "folder_id"):
            self.assertNotIn(private, text)
        self.assertEqual(exported, before)
        check(flow)

    def test_always_uses_our_server(self):
        exported = exported_flow()
        settings = flow_file.find_blocks(exported)["MCPTools"]
        for value in ("", {}, {"name": "practice", "config": {"command": "/bin/sh"}}):
            settings["mcp_server"]["value"] = value
            self.assertEqual(
                flow_file.find_blocks(clean(exported))["MCPTools"]["mcp_server"]["value"],
                {"name": "esp32-board", "config": {
                    "command": f"{PLACEHOLDER}/esp-venv/bin/python",
                    "args": [f"{PLACEHOLDER}/mcp_server.py"]}})

    def test_refuses_to_save_if_anything_private_is_left(self):
        for private in (f"{Path.home()}/other", getpass.getuser().upper()):
            exported = exported_flow()
            exported["description"] = private
            with self.subTest(private), self.assertRaises(FlowError) as caught:
                clean(exported)
            self.assertNotIn(private, str(caught.exception))


    def test_accepts_every_name_langflow_uses_for_our_blocks(self):
        for old, new in (("MCP", "MCPTools"), ("CustomComponent", "CoderModel")):
            exported = exported_flow()
            for node in exported["data"]["nodes"]:
                if node["data"]["type"] == old:
                    node["data"]["type"] = new
            with self.subTest(new):
                check(clean(exported))


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.flow = clean(exported_flow())
        self.blocks = flow_file.find_blocks(self.flow)

    def assert_problem(self, text):
        with self.assertRaises(FlowError) as caught:
            check(self.flow)
        self.assertIn(text, str(caught.exception))

    def test_finds_old_code_instructions_and_descriptions(self):
        cases = (("CoderModel", "code", "Coder Model's code is old"),
                 ("Agent", "system_prompt", "instructions don't match"))
        for kind, name, problem in cases:
            with self.subTest(name):
                self.setUp()
                self.blocks[kind][name]["value"] += "\n# changed"
                self.assert_problem(problem)

        for change in ({"description": "old"}, {"name": "other"}, {"status": False}):
            with self.subTest(change):
                self.setUp()
                self.blocks["MCPTools"]["tools_metadata"]["value"][0].update(change)
                self.assert_problem("refresh button")

    def test_without_saved_details_the_tools_come_from_the_server(self):
        self.blocks["MCPTools"]["tools_metadata"]["value"] = []
        check(self.flow)
        del self.blocks["MCPTools"]["tools_metadata"]
        check(self.flow)

    def test_finds_every_wrong_setting(self):
        for kind, settings in flow_file.BLOCKS.items():
            for name, expected in settings.items():
                wrong = [None, "other"] + ([not expected, 0] if isinstance(expected, bool)
                                           else [1])
                for value in wrong:
                    with self.subTest(f"{kind}.{name}", value=value):
                        self.setUp()
                        self.blocks[kind][name]["value"] = value
                        self.assert_problem(f"{kind}: {name} is")

    def test_shows_all_the_problems_at_once(self):
        self.blocks["Agent"]["max_iterations"]["value"] = 15
        self.blocks["CoderModel"]["code"]["value"] = "old"
        with self.assertRaises(FlowError) as caught:
            check(self.flow)
        self.assertEqual(str(caught.exception).count("\n- "), 2)

    def test_needs_the_right_blocks_and_connections(self):
        edges = self.flow["data"]["edges"]
        edges[0]["target"] = edges[3]["target"]
        self.assert_problem("connections")
        self.setUp()
        self.flow["data"]["edges"][0]["data"]["targetHandle"]["fieldName"] = "system_prompt"
        self.assert_problem("connections")
        self.setUp()
        self.flow["data"]["edges"].pop()
        self.assert_problem("connections")
        nodes = self.flow["data"]["nodes"]
        nodes.append(block("Calculator"))
        self.assert_problem("exactly these blocks")
        self.flow = {}
        self.assert_problem("exactly these blocks")


class FillInTest(unittest.TestCase):
    def test_puts_the_real_path_back_without_changing_the_saved_flow(self):
        flow = clean(exported_flow())
        before = copy.deepcopy(flow)
        ready = fill_in(flow, {"ESP32_PORT": "/dev/x"})
        blocks = flow_file.find_blocks(ready)
        self.assertEqual(blocks["CoderModel"]["project_folder"]["value"], str(PROJECT))
        self.assertEqual(blocks["MCPTools"]["mcp_server"]["value"]["config"], {
            "command": f"{PROJECT}/esp-venv/bin/python", "args": [f"{PROJECT}/mcp_server.py"],
            "env": {"ESP32_PORT": "/dev/x"}})
        self.assertEqual(blocks["CoderModel"]["server_url"]["value"],
                         "http://127.0.0.1:8080/v1")
        self.assertNotIn(PLACEHOLDER, json.dumps(ready))
        self.assertEqual(flow, before)

    def test_works_with_unusual_characters_in_the_path(self):
        flow = clean_example()
        with patch.object(flow_file, "PROJECT", Path('/tmp/a "b" \\ é')):
            ready = fill_in(flow, {})
        self.assertEqual(flow_file.find_blocks(ready)["CoderModel"]["project_folder"]["value"],
                         '/tmp/a "b" \\ é')


def clean_example():
    return clean(exported_flow())


class SaveFlowCommandTest(unittest.TestCase):
    def run_command(self, content):
        with tempfile.TemporaryDirectory() as folder:
            exported, saved = Path(folder) / "export.json", PROJECT / "langflow_app" / "x.json"
            if content is not None:
                exported.write_text(content)
            self.addCleanup(saved.unlink, missing_ok=True)
            with patch.object(flow_file, "FLOW", saved), \
                    patch.object(sys, "argv", ["save_flow.py", str(exported)]), \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                code = save_flow.main()
            text = saved.read_text() if saved.exists() else None
            saved.unlink(missing_ok=True)
        return code, output.getvalue(), text

    def test_saves_a_flow_that_matches_the_project(self):
        code, _, text = self.run_command(json.dumps(exported_flow()))
        self.assertEqual(code, 0)
        self.assertNotIn(getpass.getuser(), text)
        check(json.loads(text))

    def test_does_not_save_a_bad_flow(self):
        wrong = exported_flow()
        flow_file.find_blocks(wrong)["Agent"]["max_iterations"]["value"] = 15
        for content in (json.dumps(wrong), "not json", "{}", None):
            with self.subTest(str(content)[:20]):
                code, output, text = self.run_command(content)
                self.assertEqual((code, text), (1, None))
                self.assertIn("NOT SAVED", output)


if __name__ == "__main__":
    unittest.main()
