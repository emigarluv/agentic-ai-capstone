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
from unittest.mock import patch

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from lfx.base.mcp.util import MCPStdioClient, update_tools
from lfx.components.models_and_agents.agent import AgentComponent
from lfx.custom import Component
from lfx.custom.utils import build_custom_component_template

from harness import config, runfile
from langflow_app import coder_model
from langflow_app.coder_model import (CoderModel, RequestError, ServerError, SetupError,
                                      describe_tool, is_submission, read_request,
                                      write_conversation, write_repair)
from tests.run_helpers import TASK, RunTest

FILE = Path(coder_model.__file__)
PROJECT = FILE.parent.parent
MODEL = config.MODEL_FILE


def run_on_board(request_id: str, code: str, seconds: float) -> str:
    """Run test code.

    This doesn't grade the code.
    """
    return f"ran {code!r} for {seconds} s"


def submit(request_id: str, code: str) -> str:
    """Grade the final code."""
    return "PASS"


def practice(text: str) -> str:
    """A tool that doesn't use the run file."""
    return text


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
            (RUN.replace("hi", "\\ud800"), "a character that can't be used"),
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
            (request("submit", code="x", request_id="call_1"), "Unknown input: request_id"),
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


    def test_knows_which_invalid_replies_use_a_submission(self):
        submission = request("submit", code="print('hi')")
        uses_one = [submission[:-1], f"Sure! {submission}", f"{submission}\n{RUN}",
                    '{"name": "submit", "arguments": {"code": "print(',
                    '{"name": "submit", "arguments": {"code": """x"""}}',
                    request("submit", code="x", task=2)]
        does_not = ["", "I'll submit the code.", RUN[:-1], request("submit"),
                    request("submit", code=""), request("submit", code=" "),
                    request("submit", code=5), '{"name": "submit", "arguments": {"code": ""',
                    request(code='{"name": "submit", "arguments": {"code": "x"}}')[:-1]]
        for reply in uses_one:
            self.assertTrue(is_submission(reply), reply)
        for reply in does_not:
            self.assertFalse(is_submission(reply), reply)


class WriteConversationTest(unittest.TestCase):
    def test_includes_earlier_requests_and_results(self):
        chat = write_conversation([
            SystemMessage("Be brief."),
            HumanMessage("Print hi."),
            AIMessage("", tool_calls=[{"name": "run_on_board", "id": "1",
                                       "args": {"request_id": "1", **RUN_INPUTS}}]),
            ToolMessage("Output:\nhi", name="run_on_board", tool_call_id="1"),
            AIMessage("", tool_calls=[{"name": "submit", "id": "2",
                                       "args": {"request_id": "2", "code": "é"}}]),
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

    def test_pasted_instructions_are_always_the_same(self):
        text = (PROJECT / "agent" / "AGENTS.md").read_text()
        for pasted in (text, text.strip(), f"\n\n{text}\n  "):
            system = write_conversation([SystemMessage(pasted)], TOOLS)[0]["content"]
            self.assertTrue(system.startswith(text.strip() + "\n\nTools:\n"))

    def test_7b_never_sees_the_request_id(self):
        self.assertNotIn("request_id", json.dumps(TOOLS))
        self.assertEqual(TOOLS[0]["parameters"]["required"], ["code", "seconds"])
        with self.assertRaises(SetupError) as caught:
            describe_tool(StructuredTool.from_function(practice))
        self.assertIn("practice can't be used", str(caught.exception))


class FakeServer(BaseHTTPRequestHandler):
    """A pretend llama-server that sends prepared replies."""

    def do_GET(self):
        self.answer(200, {"object": "list", "data": [
            {"id": f"/Users/me/{self.server.model}", "object": "model", "created": 0,
             "owned_by": "me", "meta": self.server.meta}]})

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


class ServerTest(RunTest):
    def setUp(self):
        super().setUp()
        self.server = HTTPServer(("127.0.0.1", 0), FakeServer)
        self.server.model, self.server.requests, self.server.replies = MODEL, [], []
        self.server.meta = {"n_ctx": config.CONTEXT_SIZE}
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.settings = {"server_url": f"http://127.0.0.1:{self.server.server_port}/v1",
                         "project_folder": str(PROJECT)}
        self.start()

    def model(self, *replies, **settings):
        """Build the model the way Langflow does, but use the fake server."""
        self.server.replies = list(replies)
        return CoderModel(**{**self.settings, **settings}).build_model()

    def ask(self, *replies, history=(), prompt=TASK.prompt, **settings):
        return self.model(*replies, **settings).bind_tools(make_tools()).invoke(
            [HumanMessage(prompt), *history])

    def finish(self, answer, outcome="finished", **counts):
        """Do what the server and Agent do with a request. Return the new messages."""
        call = answer.tool_calls[0]
        inputs = {k: v for k, v in call["args"].items() if k != "request_id"}
        self.run_file.start_request(call["id"], call["name"], inputs)
        result = self.run_file.finish_request(call["id"], outcome, "message", **counts)
        return [answer, ToolMessage(json.dumps(result), name=call["name"],
                                    tool_call_id=call["id"])]

    def read(self, number, name):
        return (self.run_file.folder / f"request_{number:02d}" / name).read_text()


class CoderChatTest(ServerTest):
    def test_saves_a_valid_request_then_gives_it_to_the_agent(self):
        answer = self.ask(RUN)
        [call] = answer.tool_calls
        self.assertEqual((answer.content, call["name"]), ("", "run_on_board"))
        self.assertEqual(call["args"], {"request_id": call["id"], **RUN_INPUTS})
        [saved] = self.run_file.read()["requests"]
        self.assertEqual((saved["id"], saved["status"], saved["tool"], saved["arguments"]),
                         (call["id"], "saved", "run_on_board", RUN_INPUTS))
        self.assertEqual(self.used(), (1, 0, 0))

    def test_uses_the_settings_in_the_run_file(self):
        self.run_file = runfile.create_run(TASK, 7, MODEL, self.reset_board)
        self.ask(RUN)
        sent = self.server.requests[0]
        self.assertEqual({key: value for key, value in sent.items() if key != "messages"}, {
            "model": MODEL, "temperature": 0.2, "seed": 7, "max_tokens": 1024, "stream": False})
        self.assertEqual([m["role"] for m in sent["messages"]], ["system", "user"])

    def test_tells_7b_what_is_wrong_and_asks_again(self):
        wrong = request("submit", code="x", extra=1)
        answer = self.ask(wrong, (RUN, "length"), "  ", "I'm done.", RUN)
        self.assertEqual(answer.tool_calls[0]["name"], "run_on_board")
        self.assertEqual(self.used(), (5, 0, 1))

        sent = self.server.requests
        self.assertEqual(sent[1]["messages"][:2], sent[0]["messages"])
        self.assertEqual(sent[1]["messages"][2], {"role": "assistant", "content": wrong})
        reasons = ("Unknown input: extra.", "cut off", "empty", "no tool request")
        for number, reason in enumerate(reasons, start=1):
            last = sent[number]["messages"][-1]
            self.assertEqual(last["role"], "user")
            self.assertIn(reason, last["content"])
            self.assertTrue(last["content"].endswith(coder_model.HOW_TO_ASK))

    def test_saves_every_prompt_and_reply(self):
        self.ask("I'm not sure.", RUN)
        for number, reply in ((1, "I'm not sure."), (2, RUN)):
            self.assertEqual(json.loads(self.read(number, "prompt.json")),
                             self.server.requests[number - 1]["messages"])
            self.assertEqual(self.read(number, "reply.txt"), reply)
        first, second = (json.loads(self.read(n, "model.json")) for n in (1, 2))
        self.assertEqual((first["valid"], first["problem"], second["valid"]),
                         (False, "There's no tool request in your reply.", True))
        self.assertEqual(second["finish_reason"], "stop")
        self.assertGreater(second["seconds"], 0)

    def test_15_invalid_replies_end_the_run(self):
        answer = self.ask(*["not a request"] * 20)
        self.assertEqual((len(self.server.requests), answer.tool_calls), (15, []))
        self.assertEqual(answer.content,
                         "Run over: failed. It reached the limit of 15 tool requests.")

    def test_5_invalid_submissions_end_the_run(self):
        answer = self.ask(*[request("submit", code="x")[:-1]] * 20)
        self.assertEqual(len(self.server.requests), 5)
        self.assertIn("limit of 5 submissions", answer.content)

    def test_a_normal_reply_never_ends_the_run(self):
        history = self.finish(self.ask(RUN))
        answer = self.ask("It works!", request("submit", code="x"), history=history)
        self.assertEqual(answer.tool_calls[0]["name"], "submit")

    def test_does_not_ask_7b_after_the_run_ends(self):
        history = self.finish(self.ask(request("submit", code="x")), "pass", submissions=1)
        self.server.requests.clear()
        answer = self.ask(history=history)
        self.assertEqual((answer.content, answer.tool_calls),
                         ("Run over: passed on submission 1.", []))
        self.assertEqual(self.server.requests, [])


class RecoveryTest(ServerTest):
    """Stuck recovery, rules 2 and 3."""

    def test_leaves_out_stuck_replies_and_changes_the_temperature(self):
        self.ask("bad", ("long", "length"), ("longer", "length"), RUN)
        sent = self.server.requests
        self.assertEqual([r["temperature"] for r in sent], [0.2, 0.2, 0.2, 0.7])
        # Only the first reply stays in the prompt. 7B still learns what was wrong.
        last = sent[3]["messages"]
        self.assertEqual([m["content"] for m in last if m["role"] == "assistant"], ["bad"])
        self.assertIn("too long", last[-1]["content"])
        saved = self.run_file.read()["requests"]
        self.assertEqual([r.get("rule") for r in saved], [None, 2, 2, None])
        self.assertEqual(self.read(2, "reply.txt"), "long")

    def test_recovery_can_be_turned_off(self):
        self.start(recovery=False)
        self.ask("same", "same", ("long", "length"), RUN)
        sent = self.server.requests
        self.assertEqual({r["temperature"] for r in sent}, {0.2})
        self.assertEqual([m["content"] for m in sent[3]["messages"] if m["role"] == "assistant"],
                         ["same", "same", "long"])
        self.assertNotIn("already sent", json.dumps(sent))


class RepairTest(ServerTest):
    """Stuck recovery, rule 4."""

    def fail_twice(self, **start):
        """Send a program that fails, then an exact copy. Return the Agent's messages."""
        self.start(**start)
        history = self.finish(self.ask(RUN), "error", board_runs=1)
        return history + self.finish(self.ask(RUN, history=history), "error", repeat_of=1)

    def test_a_copied_program_gets_a_short_repair_prompt(self):
        history = self.fail_twice()
        # The new code isn't changed, and it goes to the same tool with the same limit.
        answer = self.ask("It stopped early.\n```python\nprint('new')\n```", history=history)
        [call] = answer.tool_calls
        self.assertEqual((call["name"], call["args"]),
                         ("run_on_board", {"request_id": call["id"], **RUN_INPUTS,
                                           "code": "print('new')\n"}))
        system, user = self.server.requests[-1]["messages"]
        self.assertTrue(system["content"].startswith("You fix MicroPython programs"))
        for text in (f"Task: {TASK.prompt}", RUN_INPUTS["code"], "Result: error\nmessage"):
            self.assertEqual(user["content"].count(text), 1)
        self.assertNotIn("repeat", user["content"])
        self.assertEqual([r["repair"] for r in self.run_file.read()["requests"]],
                         [False, False, True])

        # It keeps repairing until a program runs. Then the copies are left out.
        history += self.finish(answer, "timeout", board_runs=1)
        answer = self.ask("no code", "```python\nprint('newer')\n```", history=history)
        self.assertIn("Result: timeout", self.server.requests[-1]["messages"][1]["content"])
        self.assertIn("exactly one python code block",
                      self.server.requests[-1]["messages"][-1]["content"])
        history += self.finish(answer, "finished", board_runs=1)
        self.ask(RUN, history=history)
        normal = [m["content"] for m in self.server.requests[-1]["messages"]]
        self.assertIn("Tools:", normal[0])
        self.assertEqual(sum(RUN_INPUTS["code"] in text for text in normal[1:]), 1)

    def test_a_copied_invalid_reply_gets_a_prompt_for_normal_python(self):
        for tool, inputs in (("run_on_board", {"seconds": 10}), ("submit", {})):
            self.start()
            bad = '{"name": "%s", "arguments": {"code": """print(1)"""}}' % tool
            answer = self.ask(bad, bad, "no code", "```python\nprint('new')\n```")
            [call] = answer.tool_calls
            self.assertEqual((call["name"], call["args"]),
                             (tool, {"request_id": call["id"], **inputs,
                                     "code": "print('new')\n"}))
            sent = [r["messages"] for r in self.server.requests[-4:]]
            self.assertIn("Tools:", sent[1][0]["content"])
            self.assertEqual((len(sent[2]), "Tools:" in sent[2][0]["content"]), (2, False))
            self.assertIn(f"Task: {TASK.prompt}", sent[2][1]["content"])
            self.assertNotIn(bad, json.dumps(sent[2:]))
            self.assertIn("exactly one python code block", sent[3][-1]["content"])
            self.assertEqual(self.used()[0], 4)  # every reply still counts

    def test_the_repair_prompt_has_the_board_facts_and_help(self):
        prompt = write_repair([SystemMessage("Intro.\n\nBoard:\n- A fact.\n\nTools:\n- x")],
                              {"task": "t", "tool": "submit", "arguments": {"code": "c"},
                               "outcome": "error", "message": "m", "help": ["a guide"]})
        self.assertEqual(prompt[0]["content"],
                         "You fix MicroPython programs for an ESP32.\n\nBoard:\n- A fact.")
        self.assertIn("Help you looked up:\na guide", prompt[1]["content"])

    def test_it_only_starts_after_a_copy_when_recovery_is_on(self):
        history = self.finish(self.ask(RUN), "error", board_runs=1)
        self.ask(RUN, history=history)
        self.assertIn("Tools:", self.server.requests[-1]["messages"][0]["content"])
        self.ask(RUN, history=self.fail_twice(recovery=False))
        self.assertIn("Tools:", self.server.requests[-1]["messages"][0]["content"])


class StopTest(ServerTest):
    """Problems that aren't 7B's fault."""

    def test_setup_mistakes_do_not_use_the_run(self):
        with self.assertRaises(runfile.RunError):
            self.ask(RUN, prompt="Do something else.")
        for folder in ("", "  ", "/does/not/exist"):
            with self.subTest(folder), self.assertRaises(SetupError):
                self.ask(RUN, project_folder=folder)
        with self.assertRaises(SetupError):  # no tools are connected
            self.model(RUN).invoke(TASK.prompt)
        with runfile.hold("turn"), self.assertRaises(runfile.RunError):
            self.ask(RUN)
        with self.assertRaises(NotImplementedError):
            self.model().bind_tools(make_tools(), tool_choice="any")
        self.assertEqual((self.server.requests, self.used()), ([], (0, 0, 0)))
        self.assertEqual(len(self.ask(RUN).tool_calls), 1)  # the run still works

        (config.RUNS_DIR / ".active").unlink()
        with self.assertRaises(runfile.RunError):
            self.ask(RUN)

    def test_only_one_chat_can_use_a_run(self):
        self.ask(RUN)
        with self.assertRaises(runfile.RunError):
            self.ask(RUN)
        self.assertEqual((len(self.server.requests), self.used()), (1, (1, 0, 0)))

    def test_a_run_can_only_use_its_own_model(self):
        for run_model, loaded in ((MODEL, "other.gguf"), (MODEL, config.PRACTICE_MODEL),
                                  (config.PRACTICE_MODEL, MODEL)):
            self.start(model=run_model)
            self.server.model = loaded
            with self.subTest(loaded), self.assertRaises(ServerError) as caught:
                self.ask(RUN)
            self.assertIn(f"has {loaded} loaded", str(caught.exception))
            self.assertNotIn("/Users/me", str(caught.exception))
            self.assertEqual(self.ended()[0], "running")  # you can load it and try again
        self.assertEqual(self.server.requests, [])

    def test_a_run_needs_all_of_its_tools(self):
        self.start(setup="D")
        with self.assertRaises(SetupError):  # only two tools are connected
            self.ask(RUN)
        self.assertEqual((self.server.requests, self.ended()[0]), ([], "running"))

    def test_a_run_needs_the_right_context_size(self):
        for meta in ({"n_ctx": 8192}, {}, None):
            self.server.meta = meta
            with self.subTest(meta), self.assertRaises(ServerError) as caught:
                self.ask(RUN)
            self.assertIn(f"Start llama-server with -c {config.CONTEXT_SIZE}",
                          str(caught.exception))
        self.assertEqual((self.server.requests, self.ended()[0]), ([], "running"))

    def test_a_server_that_is_off_does_not_use_the_run(self):
        with self.assertRaises(ServerError) as caught:
            self.ask(server_url="http://127.0.0.1:1/v1")
        self.assertIn("Can't reach llama-server", str(caught.exception))
        self.assertEqual(self.ended()[0], "running")

    def test_a_server_problem_during_the_run_is_not_7bs_mistake(self):
        answer = self.ask("not a request")  # then the fake server sends an error
        self.assertIn("llama-server request failed", answer.content)
        self.assertEqual((len(self.server.requests), self.used()), (2, (1, 0, 0)))
        self.assertEqual(self.ended(), ("harness_error", "system_problem"))

    def test_a_mistake_in_our_code_is_not_7bs_mistake(self):
        with patch.object(coder_model, "read_request", side_effect=KeyError("oops")):
            answer = self.ask(RUN)
        self.assertIn("KeyError", answer.content)
        self.assertEqual(self.ended(), ("harness_error", "system_problem"))

    def test_a_result_that_never_came_back_is_not_7bs_mistake(self):
        answer = self.ask(RUN)
        call = answer.tool_calls[0]
        error = ToolMessage("bad input", name=call["name"], tool_call_id=call["id"],
                            status="error")
        self.assertIn("no saved result", self.ask(RUN, history=[answer, error]).content)
        self.assertEqual(self.ended(), ("harness_error", "system_problem"))


class LangflowTest(ServerTest):
    def test_langflow_can_load_the_file(self):
        # Langflow does this when you paste the code into a custom component.
        template, component = build_custom_component_template(Component(_code=FILE.read_text()))
        self.assertEqual(template["display_name"], "Coder Model")
        self.assertEqual([(o["display_name"], o["types"]) for o in template["outputs"]],
                         [("Language Model", ["LanguageModel"])])
        values = {name: field["value"] for name, field in template["template"].items()
                  if isinstance(field, dict) and name != "code"}
        self.assertEqual(values, {"project_folder": "", "server_url": "http://127.0.0.1:8080/v1"})

        # The copy Langflow loaded must also build a working model.
        self.server.replies = [RUN]
        component.set(**self.settings)
        answer = component.build_model().bind_tools(make_tools()).invoke(TASK.prompt)
        self.assertEqual(answer.tool_calls[0]["args"]["code"], RUN_INPUTS["code"])

    def run_agent(self, *replies):
        """Use Langflow's Agent limits and MCP code with our real server.

        The server's USB port doesn't exist, so nothing can reach the board.
        """
        model = self.model(*replies)

        async def run():
            client = MCPStdioClient(tool_execution_timeout=180)
            try:
                _, tools, _ = await update_tools("esp32-board", {
                    "command": str(PROJECT / "esp-venv/bin/python"),
                    "args": [str(PROJECT / "mcp_server.py")],
                    "env": {"ESP32_PORT": "/dev/does-not-exist",
                            "ESP32_RUNS_DIR": str(config.RUNS_DIR)},
                }, mcp_stdio_client=client)
                settings = SimpleNamespace(
                    max_iterations=35, tools=tools, handle_parsing_errors=False,
                    _gated_interrupt_on=lambda: {})
                agent = create_agent(model=model, tools=tools, system_prompt="Be brief.",
                                     middleware=AgentComponent._build_middleware(settings, model))
                limit = AgentComponent._compute_recursion_limit(settings)
                final = None
                async for event in agent.astream_events(
                        {"messages": [("user", TASK.prompt)]}, version="v2",
                        config={"recursion_limit": limit}):
                    if event["event"] == "on_chain_end" and event["name"] == "LangGraph":
                        final = event["data"]["output"]["messages"]
                return final
            finally:
                await client.disconnect()

        return asyncio.run(run())

    def test_the_agent_uses_the_real_server_until_the_run_ends(self):
        # Each program is different, so rule 4 isn't used.
        blocked = [request("submit", code=f"import os  # {n}") for n in range(9)]
        messages = self.run_agent("oops", request(code="import os", seconds=5), *blocked)
        self.assertEqual(messages[-1].content,
                         "Run over: failed. It reached the limit of 5 submissions.")
        results = [json.loads(m.content) for m in messages if isinstance(m, ToolMessage)]
        self.assertEqual([r["outcome"] for r in results], ["blocked"] * 6)
        self.assertEqual([r["submissions_left"] for r in results], [5, 4, 3, 2, 1, 0])
        self.assertEqual((len(self.server.requests), self.used()), (7, (7, 0, 5)))

        # 7B saw its earlier request and the result, but not the request ID.
        sent = self.server.requests[2]["messages"]
        self.assertEqual(sent[-2]["content"], request(code="import os", seconds=5))
        self.assertTrue(sent[-1]["content"].startswith("Result from run_on_board:\n{"))
        self.assertNotIn("request_id", json.dumps(self.server.requests))

        # Every reply has its evidence.
        for number in range(1, 8):
            names = {p.name for p in (self.run_file.folder / f"request_{number:02d}").iterdir()}
            self.assertEqual(names, {"prompt.json", "reply.txt", "model.json"}
                             | (set() if number == 1 else {"code.py", "result.json"}))

    def test_7b_only_sees_the_tools_in_its_setup(self):
        for setup, tools in config.SETUPS.items():
            self.start(setup=setup)
            self.server.requests.clear()
            self.run_agent(*["not a request"] * 15)
            system = self.server.requests[0]["messages"][0]["content"]
            found = [name for name in config.SETUPS["D"] if f'{{"name": "{name}"' in system]
            self.assertEqual(found, tools)

    def test_our_limit_ends_the_run_before_langflows_limits(self):
        messages = self.run_agent(*[request(code=f"import os  # {n}", seconds=5)
                                    for n in range(20)])
        self.assertEqual(messages[-1].content,
                         "Run over: failed. It reached the limit of 15 tool requests.")
        self.assertEqual(sum(isinstance(m, ToolMessage) for m in messages), 15)
        self.assertEqual((len(self.server.requests), self.used()), (15, (15, 0, 0)))

    def test_a_usb_problem_stops_the_agent(self):
        messages = self.run_agent(*[request("submit", code="print('hi')")] * 5)
        self.assertTrue(messages[-1].content.startswith("Run over: "))
        self.assertEqual((len(self.server.requests), self.used()), (1, (1, 1, 0)))
        self.assertEqual(self.ended(), ("harness_error", "system_problem"))


if __name__ == "__main__":
    unittest.main()
