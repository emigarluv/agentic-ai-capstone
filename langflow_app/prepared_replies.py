"""Stands in for llama-server during check 1 in step 3, so 7B isn't needed.

It sends three prepared replies: a bad reply, a valid request, and a final reply.
Before each one, it checks what Coder Model sent. From the project folder, run:
    esp-venv/bin/python langflow_app/prepared_replies.py

It uses the same port as llama-server, so turn llama-server off first. It stops after
the last reply or a failed check, so it can't be mistaken for 7B later.
"""

import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

PORT = 8080
MODEL = "qwen2.5-coder-7b-instruct-q4_k_m.gguf"  # the name Coder Model looks for
REQUEST = json.dumps({"name": "practice", "arguments": {"text": "hello"}})
RESULT = re.compile(r"Result from practice:\nReceived: hello\nCode: ([0-9a-f]{8})")


def next_reply(number: int, messages: list[dict]) -> tuple[str, bool, str]:
    """Return what to check, whether it's right, and the prepared reply."""
    first, last = messages[0]["content"], messages[-1]["content"]
    if number == 1:
        return ("Coder Model sent the practice tool", '"name": "practice"' in first,
                "I'll use the practice tool now.")  # bad on purpose: there's no request
    if number == 2:
        return ("Coder Model rejected the bad reply and asked again",
                "There's no tool request" in last, REQUEST)
    found = RESULT.fullmatch(last.strip())
    return ("The practice tool ran, and its result came back", bool(found),
            f"Check 1 works. The code is {found[1]}." if found else "")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.answer(200, {"object": "list", "data": [
            {"id": MODEL, "object": "model", "created": 0, "owned_by": "prepared"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.number += 1
        name, passed, reply = next_reply(self.server.number, body["messages"])
        print(f"{'PASS' if passed else 'FAIL'}: {name}", flush=True)
        if passed:
            self.answer(200, {
                "id": "x", "object": "chat.completion", "created": 0, "model": MODEL,
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": reply}}]})
        else:
            print(f"The last message was:\n{body['messages'][-1]['content']}", flush=True)
            self.answer(500, {"error": {"message": f"Check 1 failed: {name}"}})

        if not passed or self.server.number == 3:
            self.server.passed = passed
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
    server.number, server.passed = 0, False
    print("Ready. Send the check 1 message in Langflow. Press Ctrl+C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped before check 1 finished.")
        return 1
    finally:
        server.server_close()
    print("CHECK 1 PASSED HERE. Now look for the same code in Langflow's tool result and "
          "final reply." if server.passed else "CHECK 1 FAILED")
    return 0 if server.passed else 1


if __name__ == "__main__":
    sys.exit(main())
