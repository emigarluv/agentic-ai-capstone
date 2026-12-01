"""Coder Model tests. They use prepared replies, so they don't need 7B or the board.

These need Langflow's packages. From the project folder, run:
    ~/langflow-env/bin/python -m unittest langflow_app.test_coder_model
"""

import asyncio
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from lfx.components.models_and_agents.agent import AgentComponent
from lfx.custom import Component
from lfx.custom.utils import build_custom_component_template

from langflow_app import coder_model
from langflow_app.coder_model import (CoderChat, CoderModel, RequestError, ServerError,
                                      describe_tool, read_request, write_conversation)

FILE = Path(coder_model.__file__)
MODEL = "qwen2.5-coder-7b-instruct-q4_k_m.gguf"


def run_on_board(code: str, seconds: float) -> str:
    """Run test code.

    This doesn't grade the code.
    """
    return f"ran {code!r} for {seconds} s"


def submit(code: str) -> str:
    """Grade the final code."""
    return "PASS"


def make_tools():
    return [StructuredTool.from_function(run_on_board), StructuredTool.from_function(submit)]


TOOLS = [describe_tool(tool) for tool in make_tools()]


def request(name="run_on_board", **arguments):
    return json.dumps({"name": name, "arguments": arguments})


RUN = request(code="print('hi')", seconds=5)
RUN_INPUTS = {"code": "print('hi')", "seconds": 5}


class ReadRequestTest(unittest.TestCase):
    def test_accepts_one_valid_request(self):
        cases = {
            "plain JSON": RUN,
            "spaces around it": f"\n  {RUN}  \n",
            "spread over several lines": json.dumps(json.loads(RUN), indent=2),
            "a json block": f"```json\n{RUN}\n```",
            "JSON in capital letters": f"```JSON\n{RUN}\n```",
            "text around a block": f"Let's test it:\n```json\n{RUN}\n```\nThen we'll see.",
        }
        for name, reply in cases.items():
            with self.subTest(name):
                self.assertEqual(read_request(reply, TOOLS), ("run_on_board", RUN_INPUTS))
        self.assertEqual(read_request(request("submit", code="x"), TOOLS),
                         ("submit", {"code": "x"}))

    def test_keeps_the_code_exactly_as_written(self):
        code = "# café \U0001f600   \"quotes\" {'a': [1]}\n\tprint('a\\nb')  \n"
        for reply in (request("submit", code=code),
                      json.dumps({"name": "submit", "arguments": {"code": code}},
                                 ensure_ascii=False)):
            self.assertEqual(read_request(reply, TOOLS)[1]["code"], code)
        # 7B may use a real line break in the code instead of \n.
        reply = '{"name": "submit", "arguments": {"code": "a = 1\nprint(a)"}}'
        self.assertEqual(read_request(reply, TOOLS)[1]["code"], "a = 1\nprint(a)")

    def test_rejects_everything_else_and_says_why(self):
        block = f"```json\n{RUN}\n```"
        bad_format = "Use plain JSON or exactly one complete json block."
        cases = [
            ("", "no tool request"),
            ("I'll run the code now.", "no tool request"),
            ("```python\nprint('hi')\n```", "no tool request"),
            # More than one request
            (f"{RUN}\n{RUN}", "exactly one"),
            (f"[{RUN}]", "exactly one"),
            (f"{block}\n{RUN}", "exactly one"),
            (f"{RUN}\n{block}", "exactly one"),
            (f"{block}\n{block}", bad_format),
            # The wrong format
            (f"Sure! {RUN}", "before the JSON"),
            (f"<tool_call>\n{RUN}\n</tool_call>", "before the JSON"),
            (f"{RUN} Done!", "after the JSON"),
            (f"```\n{RUN}\n```", bad_format),
            (f"```python\n{RUN}\n```", bad_format),
            (f"```json\n{RUN}", bad_format),
            (f"```json\nprint('hi')\n```", "must be a JSON object"),
            ("```json\n```", "must be a JSON object"),
            # Not valid JSON
            (RUN[:-1], "isn't valid"),
            (RUN.replace('"', "'").replace("'arguments'", '"arguments"'), "isn't valid"),
            ('{"name": "submit", "arguments": {"code": """x"""}}', "isn't valid"),
            ('{"name": "submit", "arguments": {"code": "a", "code": "b"}}', "more than once"),
            ('{"name": "submit", "name": "x", "arguments": {}}', "more than once"),
            (RUN.replace("5", "NaN"), "can't be used"),
            (RUN.replace("5", "-Infinity"), "can't be used"),
            (RUN.replace("5", "1e999"), "can't be used"),
            (RUN.replace("5", "9" * 5000), "isn't valid"),
            ("[" * 200_000, "isn't valid"),
            # The wrong fields, tool, or inputs
            ("{}", '"name" and "arguments"'),
            ('{"name": "submit"}', '"name" and "arguments"'),
            ('{"name": "submit", "arguments": {"code": "x"}, "id": 1}', '"name" and "arguments"'),
            ('{"name": ["submit"], "arguments": {}}', "doesn't exist"),
            (request("open_file", path="x"), "Available tools: run_on_board, submit."),
            ('{"name": "submit", "arguments": "x"}', "must be a JSON object"),
            (request("submit"), "Missing input: code."),
            (request(code="x"), "Missing input: seconds."),
            (request("submit", code="x", task=2),
             "Unknown input: task. Allowed inputs: code."),
            (request("submit", code=5), '"code" must be this type: string.'),
            (request(code="x", seconds="5"), '"seconds" must be this type: number.'),
            (request(code="x", seconds=True), '"seconds" must be this type: number.'),
            (request(code="x", seconds=None), '"seconds" must be this type: number.'),
        ]
        for reply, reason in cases:
            with self.subTest(reply=reply[:90]):
                with self.assertRaises(RequestError) as caught:
                    read_request(reply, TOOLS)
                self.assertIn(reason, str(caught.exception))

    def test_errors_never_repeat_the_code(self):
        for reply in (request("submit", code=["SECRET"]),
                      request(code="SECRET" * 500, seconds="SECRET")):
            with self.assertRaises(RequestError) as caught:
                read_request(reply, TOOLS)
            self.assertNotIn("SECRET", str(caught.exception))


class WriteConversationTest(unittest.TestCase):
    def test_includes_earlier_requests_and_results(self):
        chat = write_conversation([
            SystemMessage("Be brief."),
            HumanMessage("Print hi."),
            AIMessage("", tool_calls=[{"name": "run_on_board", "args": RUN_INPUTS, "id": "1"}]),
            ToolMessage("Output:\nhi", name="run_on_board", tool_call_id="1"),
            AIMessage("", tool_calls=[{"name": "submit", "args": {"code": "é"}, "id": "2"}]),
            ToolMessage("USB problem", name="submit", tool_call_id="2", status="error"),
            AIMessage("All done."),
        ], TOOLS)
        self.assertEqual([m["role"] for m in chat], [
            "system", "user", "assistant", "user", "assistant", "user", "assistant"])
        self.assertEqual([m["content"] for m in chat[1:]], [
            "Print hi.", RUN, "Result from run_on_board:\nOutput:\nhi",
            '{"name": "submit", "arguments": {"code": "é"}}',
            "Error from submit:\nUSB problem", "All done."])
        # Every earlier request must be in the same format that 7B has to use.
        self.assertEqual(read_request(chat[2]["content"], TOOLS), ("run_on_board", RUN_INPUTS))

    def test_lists_the_tools_and_explains_the_format(self):
        system = write_conversation([SystemMessage("Be brief."), HumanMessage("x")],
                                    TOOLS)[0]["content"]
        self.assertTrue(system.startswith("Be brief.\n\nTools:\n"))
        self.assertTrue(system.endswith(coder_model.HOW_TO_ASK))
        listed = [json.loads(line) for line in system.split("\n") if line.startswith('{"name": "')
                  and '"parameters"' in line]
        self.assertEqual(listed, TOOLS)
        self.assertEqual(TOOLS[0]["description"], "Run test code.\n\nThis doesn't grade the code.")

    def test_without_tools_the_messages_stay_the_same(self):
        self.assertEqual(write_conversation([HumanMessage("hi")], []),
                         [{"role": "user", "content": "hi"}])


class FakeServer(BaseHTTPRequestHandler):
    """A pretend llama-server that sends prepared replies."""

    def do_GET(self):
        self.answer(200, {"object": "list", "data": [
            {"id": f"/Users/me/{self.server.model}", "object": "model", "created": 0,
             "owned_by": "me"}]})

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.requests.append(json.loads(body))
        if not self.server.replies:
            return self.answer(500, {"error": {"message": "no more prepared replies"}})
        reply = self.server.replies.pop(0)
        text, reason = reply if isinstance(reply, tuple) else (reply, "stop")
        self.answer(200, {
            "id": "x", "object": "chat.completion", "created": 0, "model": self.server.model,
            "choices": [{"index": 0, "finish_reason": reason,
                         "message": {"role": "assistant", "content": text}}]})

    def answer(self, status, content):
        body = json.dumps(content).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass  # keep the test output clean


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), FakeServer)
        self.server.model, self.server.requests, self.server.replies = MODEL, [], []
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def model(self, *replies, **settings):
        """Build the model the way Langflow does, but use the fake server."""
        self.server.replies = list(replies)
        url = f"http://127.0.0.1:{self.server.server_port}/v1"
        return CoderModel(server_url=url, **settings).build_model()

    def ask(self, *replies, messages=("go",), **settings):
        return self.model(*replies, **settings).bind_tools(make_tools()).invoke(
            [HumanMessage(m) if isinstance(m, str) else m for m in messages])


class CoderChatTest(ServerTest):
    def test_puts_a_valid_request_in_tool_calls(self):
        first, second = self.ask(RUN), self.ask(RUN)
        self.assertEqual((first.content, len(first.tool_calls)), ("", 1))
        self.assertEqual((first.tool_calls[0]["name"], first.tool_calls[0]["args"]),
                         ("run_on_board", RUN_INPUTS))
        self.assertNotEqual(first.tool_calls[0]["id"], second.tool_calls[0]["id"])

    def test_uses_the_settings_in_the_plan(self):
        self.ask(RUN)
        sent = self.server.requests[0]
        self.assertEqual({key: value for key, value in sent.items() if key != "messages"}, {
            "model": MODEL, "temperature": 0.2, "seed": 42, "max_tokens": 1024, "stream": False})
        self.assertEqual([m["role"] for m in sent["messages"]], ["system", "user"])

    def test_tells_7b_what_is_wrong_and_asks_again(self):
        wrong = request("submit")
        answer = self.ask(wrong, (RUN, "length"), "  ", RUN)
        self.assertEqual(answer.tool_calls[0]["args"], RUN_INPUTS)

        sent = self.server.requests
        self.assertEqual(len(sent), 4)
        self.assertEqual(sent[1]["messages"][:2], sent[0]["messages"])
        self.assertEqual(sent[1]["messages"][2], {"role": "assistant", "content": wrong})
        for number, reason in ((1, "Missing input: code."), (2, "cut off"), (3, "empty")):
            last = sent[number]["messages"][-1]
            self.assertEqual(last["role"], "user")
            self.assertIn(reason, last["content"])
            self.assertTrue(last["content"].endswith(coder_model.HOW_TO_ASK))

    def test_stops_asking_after_the_last_try(self):
        answer = self.ask(*["not a request"] * 9)
        self.assertEqual((len(self.server.requests), answer.tool_calls), (5, []))
        self.assertIn("no valid tool request after 5 tries", answer.content)
        self.assertIn("There's no tool request in your reply.", answer.content)

        self.server.requests.clear()
        self.ask(*["not a request"] * 9, max_tries=2)
        self.assertEqual(len(self.server.requests), 2)
        with self.assertRaises(ValueError):
            self.model(max_tries=0)

    def test_allows_a_normal_reply_only_after_using_a_tool(self):
        used = [HumanMessage("go"),
                AIMessage("", tool_calls=[{"name": "submit", "args": {"code": "x"}, "id": "1"}]),
                ToolMessage("PASS", name="submit", tool_call_id="1")]
        self.assertEqual(self.ask("It passed.", messages=used).content, "It passed.")

        # A bad request is still rejected after a tool was used.
        answer = self.ask(request("submit"), RUN, messages=used)
        self.assertEqual(answer.tool_calls[0]["name"], "run_on_board")

        self.server.requests.clear()
        self.assertEqual(len(self.ask("It passed.", RUN).tool_calls), 1)
        self.assertEqual(len(self.server.requests), 2)

    def test_sharing_tools_does_not_change_the_original_model(self):
        model = self.model("hi")
        self.assertEqual(len(model.bind_tools(make_tools()).tools), 2)
        self.assertEqual(model.tools, [])
        self.assertEqual(model.invoke("hello").content, "hi")
        with self.assertRaises(NotImplementedError):
            model.bind_tools(make_tools(), tool_choice="any")

    def test_refuses_the_wrong_model(self):
        self.server.model = "other.gguf"
        with self.assertRaises(ServerError) as caught:
            self.ask(RUN)
        self.assertIn("has other.gguf loaded", str(caught.exception))
        self.assertNotIn("/Users/me", str(caught.exception))
        self.assertEqual(self.server.requests, [])

    def test_a_server_problem_is_not_7bs_mistake(self):
        with self.assertRaises(ServerError):
            self.ask()  # the fake server sends an error
        self.assertEqual(len(self.server.requests), 1)  # it didn't ask again

        closed = CoderModel(server_url="http://127.0.0.1:1/v1").build_model()
        with self.assertRaises(ServerError) as caught:
            closed.invoke("hi")
        self.assertIn("Can't reach llama-server", str(caught.exception))


class LangflowTest(ServerTest):
    def test_langflow_can_load_the_file(self):
        # Langflow does this when you paste the code into a custom component.
        template, component = build_custom_component_template(Component(_code=FILE.read_text()))
        self.assertEqual(template["display_name"], "Coder Model")
        self.assertEqual([(o["display_name"], o["types"]) for o in template["outputs"]],
                         [("Language Model", ["LanguageModel"])])
        values = {name: field["value"] for name, field in template["template"].items()
                  if isinstance(field, dict) and name != "code"}
        self.assertEqual(values, {
            "server_url": "http://127.0.0.1:8080/v1", "model_name": MODEL, "temperature": 0.2,
            "seed": 42, "max_tokens": 1024, "max_tries": 5})

        # The copy Langflow loaded must also build a working model.
        self.server.replies = [RUN]
        component.set(server_url=f"http://127.0.0.1:{self.server.server_port}/v1")
        answer = component.build_model().bind_tools(make_tools()).invoke("go")
        self.assertEqual(answer.tool_calls[0]["args"], RUN_INPUTS)

    def test_the_agent_can_use_tools_and_finish(self):
        # This uses the same steps as Langflow's Agent: its own limits, then create_agent.
        model = self.model("oops", RUN, request("submit", code="print('hi')"), "It passed.")
        tools = make_tools()
        settings = SimpleNamespace(max_iterations=15, tools=tools, handle_parsing_errors=False,
                                   _gated_interrupt_on=lambda: {})
        agent = create_agent(model=model, tools=tools, system_prompt="Be brief.",
                             middleware=AgentComponent._build_middleware(settings, model))

        async def run():
            final = None
            async for event in agent.astream_events({"messages": [("user", "Print hi.")]},
                                                    version="v2"):
                if event["event"] == "on_chain_end" and event["name"] == "LangGraph":
                    final = event["data"]["output"]["messages"]
            return final

        messages = asyncio.run(run())
        self.assertEqual([type(m).__name__ for m in messages], [
            "HumanMessage", "AIMessage", "ToolMessage", "AIMessage", "ToolMessage", "AIMessage"])
        self.assertEqual([m.content for m in messages if isinstance(m, ToolMessage)],
                         ["ran \"print('hi')\" for 5.0 s", "PASS"])
        self.assertEqual(messages[-1].content, "It passed.")

        # 7B had to replace "oops" with a request. Then it saw that request and its
        # result before choosing its next action.
        sent = [body["messages"] for body in self.server.requests]
        self.assertEqual(len(sent), 4)
        self.assertIn("There's no tool request", sent[1][-1]["content"])
        self.assertEqual([m["content"] for m in sent[2][1:]], [
            "Print hi.", RUN, "Result from run_on_board:\nran \"print('hi')\" for 5.0 s"])
        self.assertEqual(sent[3][-1]["content"], "Result from submit:\nPASS")


if __name__ == "__main__":
    unittest.main()
