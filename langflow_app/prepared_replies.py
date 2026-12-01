"""Stands in for 7B to test the flow in Langflow with the real board.

It sends four prepared replies for task 1 and checks what Coder Model sends back. It
also makes sure Langflow has the current AGENTS.md and tool descriptions. It then
waits to make sure Coder Model doesn't ask again after the run passes. From the
project folder, start a practice run. Then start this:

    esp-venv/bin/python start_run.py 1 --prepared
    esp-venv/bin/python -m langflow_app.prepared_replies

It uses the same port as llama-server, so turn llama-server off first. It also uses a
different model name. A practice run can't use 7B, and a real run can't use these
replies. It stops on its own.
"""

import inspect
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import mcp_server
from harness import config

PORT = 8080
WAIT = 30  # seconds to watch for an extra request. The last board run takes about 6.
PROJECT = Path(__file__).resolve().parent.parent
GOOD = (PROJECT / "tests" / "solutions" / "task01" / "good.py").read_text()
INSTRUCTIONS = (PROJECT / "agent" / "AGENTS.md").read_text().strip()


def ask_for(tool: str, **arguments) -> str:
    return json.dumps({"name": tool, "arguments": arguments})


def result_matches(last: str, tool: str, **expected) -> bool:
    """Check some of the values in a tool's result."""
    start = f"Result from {tool}:\n"
    if not last.startswith(start):
        return False
    result = json.loads(last[len(start):])
    return all(result.get(name) == value for name, value in expected.items())


def has_current_descriptions(first: str) -> bool:
    """Langflow's MCP Tools block uses saved descriptions, so they can be out of date."""
    return all(json.dumps(inspect.cleandoc(tool.__doc__), ensure_ascii=False) in first
               for tool in (mcp_server.run_on_board, mcp_server.submit))


# The checks before each reply, then the reply. "first" is the system message, and
# "last" is the newest message.
STEPS = [
    ([("7B would see both tools, but not the request ID",
       lambda first, last: all(text in first for text in ('"run_on_board"', '"submit"'))
       and "request_id" not in first),
      ("The Agent has the exact AGENTS.md text",
       lambda first, last: first.startswith(f"{INSTRUCTIONS}\n\nTools:\n")),
      ("The tool descriptions are current",
       lambda first, last: has_current_descriptions(first))],
     "I'll run the code now."),  # bad on purpose: there's no request
    ([("The bad reply was rejected",
       lambda first, last: "There's no tool request" in last)],
     ask_for("run_on_board", code="print('hello')", seconds=5)),
    ([("The board ran the code, and the limits are right",
       lambda first, last: result_matches(
           last, "run_on_board", outcome="finished", message="Output:\nhello",
           tool_requests_left=13, board_runs_left=9, submissions_left=5))],
     ask_for("submit", code="import os")),
    ([("The blocked code used a submission, but not a board run",
       lambda first, last: result_matches(
           last, "submit", outcome="blocked",
           tool_requests_left=12, board_runs_left=9, submissions_left=4))],
     ask_for("submit", code=GOOD)),
]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.answer(200, {"object": "list", "data": [
            {"id": config.PRACTICE_MODEL, "object": "model", "created": 0,
             "owned_by": "prepared", "meta": {"n_ctx": config.CONTEXT_SIZE}}]})

    def do_POST(self):
        messages = json.loads(
            self.rfile.read(int(self.headers["Content-Length"])))["messages"]
        number, self.server.number = self.server.number, self.server.number + 1
        if number >= len(STEPS):
            return self.fail("Coder Model asked again after the last reply", messages)

        checks, reply = STEPS[number]
        for name, check in checks:
            try:
                passed = check(messages[0]["content"], messages[-1]["content"])
            except Exception as e:  # stop the test instead of leaving it waiting
                return self.fail(f"{name} ({e!r})", messages)
            if not passed:
                return self.fail(name, messages)
            print(f"PASS: {name}", flush=True)
        self.answer(200, {
            "id": "x", "object": "chat.completion", "created": 0,
            "model": config.PRACTICE_MODEL,
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": reply}}]})
        if number == len(STEPS) - 1:
            print(f"Sent the last reply. Watching for {WAIT} seconds...", flush=True)
            timer = threading.Timer(WAIT, self.server.shutdown)
            timer.daemon = True  # don't keep the program open after a failure
            timer.start()

    def fail(self, name, messages):
        self.server.failed = True
        print(f"FAIL: {name}\nThe last message was:\n{messages[-1]['content']}", flush=True)
        self.answer(500, {"error": {"message": f"Prepared replies failed: {name}"}})
        # This has to run in another thread, or the server would wait for itself.
        threading.Thread(target=self.server.shutdown).start()

    def answer(self, status, content):
        body = json.dumps(content).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass  # only show the checks


def main() -> int:
    try:
        server = HTTPServer(("127.0.0.1", PORT), Handler)
    except OSError as e:
        print(f"Can't use port {PORT}: {e}. Is llama-server on?")
        return 2
    server.number, server.failed = 0, False
    print("Ready. Send the task in Langflow. Press Ctrl+C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped before the test finished.")
        return 1
    finally:
        server.server_close()
    if server.failed:
        print("TEST FAILED")
        return 1
    print("PASS: Coder Model didn't ask again\n"
          "ALL CHECKS PASSED HERE. Langflow should say: Run over: passed on submission 2.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
