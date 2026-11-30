"""Model client tests. They use a small fake llama-server on this computer."""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from harness import config
from harness.llm import Model, ModelError

REPLY = {
    "id": "x", "object": "chat.completion", "created": 0, "model": "fake-model",
    "choices": [{"index": 0, "finish_reason": "stop",
                 "message": {"role": "assistant", "content": "hi"}}],
    "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
}


class FakeServer(BaseHTTPRequestHandler):
    def do_GET(self):
        self.answer(200, {"object": "list", "data": [
            {"id": "/Users/me/fake-model", "object": "model", "created": 0, "owned_by": "me"}]})

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.requests.append(json.loads(body))
        self.answer(self.server.status, REPLY if self.server.status == 200
                    else {"error": {"message": "the prompt is too long"}})

    def answer(self, status, content):
        body = json.dumps(content).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass  # keep the test output clean


class ModelTest(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), FakeServer)
        self.server.status, self.server.requests = 200, []
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        url = f"http://127.0.0.1:{self.server.server_port}/v1"
        change = patch.object(config, "MODEL_URL", url)
        change.start()
        self.addCleanup(change.stop)

    def test_sends_the_right_settings_and_reads_the_reply(self):
        messages = [{"role": "user", "content": "hello"}]
        model = Model(seed=43)
        reply = model.ask(messages)

        self.assertEqual(model.name, "fake-model")  # no folder or username
        self.assertEqual((reply.text, reply.finish_reason), ("hi", "stop"))
        self.assertEqual((reply.prompt_tokens, reply.completion_tokens), (10, 2))
        self.assertEqual(self.server.requests, [{
            "model": "/Users/me/fake-model", "messages": messages, "seed": 43,
            "temperature": config.TEMPERATURE, "max_tokens": config.MAX_TOKENS,
        }])

    def test_a_server_error_becomes_a_model_error_without_retrying(self):
        self.server.status = 500
        with self.assertRaisesRegex(ModelError, "too long"):
            Model().ask([{"role": "user", "content": "hello"}])
        self.assertEqual(len(self.server.requests), 1)

    def test_a_stopped_server_becomes_a_model_error(self):
        # Port 9 is normally unused, so nothing should answer.
        with patch.object(config, "MODEL_URL", "http://127.0.0.1:9/v1"):
            with self.assertRaisesRegex(ModelError, "Can't reach llama-server"):
                Model()


if __name__ == "__main__":
    unittest.main()
