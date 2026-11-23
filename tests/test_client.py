import json
import socketserver
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from mca.llm.client import (ApiExhausted, ChatClient, ContextOverflow, Deadline, ModelConfig,
                            _Retryable, parse_stream)

CHUNKS = [
    {"id": "r1", "model": "m", "system_fingerprint": "fp1",
     "choices": [{"index": 0, "delta": {"role": "assistant", "reasoning": "Think "}}]},
    {"model": "m", "choices": [{"index": 0, "delta": {"reasoning": "more."}}]},
    {"model": "m", "choices": [{"index": 0, "delta": {"tool_calls": [
        {"id": "call_1", "index": 0, "type": "function",
         "function": {"name": "bash", "arguments": "{\"command\":"}}]}}]},
    {"model": "m", "choices": [{"index": 0, "delta": {"tool_calls": [
        {"index": 0, "function": {"arguments": " \"ls\"}"}}]}}]},
    {"model": "m", "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]},
    {"model": "m", "choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 7,
                                            "total_tokens": 12}},
]
SSE = "".join(f"data: {json.dumps(c)}\n\n" for c in CHUNKS) + "data: [DONE]\n\n"
TRUNCATED = f"data: {json.dumps(CHUNKS[0])}\n\n"
IN_STREAM_429 = TRUNCATED + 'data: {"error": {"message": "rate limit exceeded", "code": 429}}\n\n'


def server(script):
    """Serve `script` replies in order: (status, body)."""
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            calls.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            status, body = script[min(len(calls), len(script)) - 1]
            self.send_response(status)
            if status == 429:
                self.send_header("Retry-After", "0")
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *args):
            pass

    class Local(HTTPServer):
        def server_bind(self):  # skip HTTPServer's reverse-DNS getfqdn(), slow on some hosts
            socketserver.TCPServer.server_bind(self)
            self.server_name, self.server_port = "127.0.0.1", self.server_address[1]

    srv = Local(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, calls


def client(srv, **kw):
    return ChatClient(ModelConfig(name="t", model="m", max_tokens=100,
                                  base_url=f"http://127.0.0.1:{srv.server_port}/v1", **kw))


class ClientTest(unittest.TestCase):
    def run_script(self, script, **kw):
        srv, calls = server(script)
        try:
            t0 = time.monotonic()
            try:
                return client(srv, **kw).complete([{"role": "user", "content": "hi"}], []), calls, \
                    time.monotonic() - t0
            except Exception as e:  # noqa: BLE001
                return e, calls, time.monotonic() - t0
        finally:
            srv.shutdown()
            srv.server_close()

    def test_parse_stream(self):
        c = parse_stream(SSE.splitlines(keepends=True))
        self.assertEqual(c.reasoning, "Think more.")
        self.assertEqual([(t.id, t.name, t.arguments) for t in c.tool_calls],
                         [("call_1", "bash", '{"command": "ls"}')])
        self.assertEqual((c.usage["total_tokens"], c.system_fingerprint, c.response_id), (12, "fp1", "r1"))
        self.assertEqual(c.message("reasoning")["reasoning"], "Think more.")
        self.assertNotIn("reasoning", c.message("reasoning", keep_reasoning=False))

    def test_truncated_stream_keeps_partial(self):
        with self.assertRaises(_Retryable) as cm:
            parse_stream(TRUNCATED.splitlines(keepends=True))
        self.assertTrue(cm.exception.quick)
        self.assertEqual(cm.exception.partial["reasoning"], "Think ")

    def test_http_429_then_success_and_payload(self):
        c, calls, _ = self.run_script([(429, '{"error": "slow down"}'), (200, SSE)],
                                      temperature=0.5, top_p=0.9, seed=7)
        self.assertEqual((c.attempts, c.tool_calls[0].name), (2, "bash"))
        self.assertEqual(c.failed_attempts[0]["error"][:8], "HTTP 429")
        body = calls[-1]
        self.assertEqual((body["temperature"], body["top_p"], body["seed"], body["max_tokens"]),
                         (0.5, 0.9, 7, 100))
        self.assertEqual(body["stream_options"], {"include_usage": True})

    def test_truncated_stream_is_resampled_quickly_with_partial_logged(self):
        c, _, elapsed = self.run_script([(200, TRUNCATED), (200, SSE)], max_retries=2)
        self.assertLess(elapsed, 1.9)
        self.assertEqual(c.attempts, 2)
        self.assertEqual(c.failed_attempts[0]["partial"]["reasoning"], "Think ")

    def test_in_stream_rate_limit_backs_off(self):
        c, _, elapsed = self.run_script([(200, IN_STREAM_429), (200, SSE)], max_retries=2)
        self.assertEqual(c.attempts, 2)
        self.assertGreater(elapsed, 1.5)                 # backoff, not a quick resample

    def test_context_overflow_and_exhaustion(self):
        e, calls, _ = self.run_script([(400, '{"error": "maximum context length is 32768 tokens"}')])
        self.assertIsInstance(e, ContextOverflow)
        self.assertEqual(len(calls), 1)                  # never retried
        e, calls, _ = self.run_script([(401, '{"error": "bad key"}')])
        self.assertIsInstance(e, ApiExhausted)
        e, calls, _ = self.run_script([(200, TRUNCATED)], max_retries=1)
        self.assertIsInstance(e, ApiExhausted)
        self.assertEqual(len(e.failed_attempts), 2)

    def test_generation_deadline(self):
        slow = (SSE.splitlines(keepends=True)[:2] * 3)
        lines = iter(slow)

        def gen():
            for l in lines:
                time.sleep(0.05)
                yield l
        with self.assertRaises(Deadline) as cm:
            parse_stream(gen(), budget_s=0.01)
        self.assertIn("content", cm.exception.partial)


if __name__ == "__main__":
    unittest.main()


class ToolChoiceTest(unittest.TestCase):
    def test_tool_choice_sent_only_with_tools(self):
        from mca.llm.client import ChatClient
        from mca.config import get_model
        client = ChatClient.__new__(ChatClient)
        client.cfg = get_model("arc-gpt-oss-120b")
        tools = [{"type": "function", "function": {"name": "bash", "parameters": {}}}]
        self.assertEqual(client.payload([], tools, "none")["tool_choice"], "none")
        self.assertNotIn("tool_choice", client.payload([], tools))
        self.assertNotIn("tool_choice", client.payload([], None, "none"))
