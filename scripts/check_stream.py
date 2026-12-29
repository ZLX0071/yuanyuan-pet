"""Offline stream transport checks. No credentials, local profile, DNS or network."""
from http.client import HTTPResponse
from io import BufferedReader, BytesIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from yuanyuan.ai.provider import AIError, Provider

MESSAGES = [{"role": "user", "content": "你好"}]
JSON_REPLY = b'{"choices":[{"message":{"content":"OK"}}],"usage":{"total_tokens":7}}'
DONE = b"data: [DONE]\n\n"


def event(text):
    payload = {"choices": [{"index": 0, "delta": {"content": text}}]}
    return ("data: " + json.dumps(payload, ensure_ascii=False) + "\n\n").encode()


class Stream(unittest.TestCase):
    def setUp(self):
        dns = patch("socket.getaddrinfo", return_value=[(0, 0, 0, "", ("8.8.8.8", 443))])
        self.lookup = dns.start()
        self.addCleanup(dns.stop)
        opener = patch("urllib.request.build_opener")
        self.open = opener.start().return_value.open
        self.addCleanup(opener.stop)
        self.client = Provider({"api_key": "dummy", "base_url": "https://gateway.invalid/v1"})
        self.parts = []

    def ask(self, **kwargs):
        return self.client.chat(MESSAGES, on_delta=self.parts.append, **kwargs)

    def test_incremental_utf8_and_usage(self):
        first = (b"\xef\xbb\xbf: keepalive\r\n\r\nevent: message\r\n"
                 b'data: {"choices":[{"delta":{"role":"assistant","content":null}}]}\r\n\r\n'
                 b'data: {"choices":[{"delta":{"reasoning_content":"private"}}]}\n\n' + event("小狗"))
        last = (event(" 🐾") + b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n'
                b'data: {"choices":[],\ndata: "usage":{"total_tokens":19}}\n\n' + DONE)
        self.open.return_value = stream = BytesIO(first + last)
        offsets = []

        def part(text):
            offsets.append(stream.tell())
            self.parts.append(text)

        self.assertEqual(self.client.chat(MESSAGES, on_delta=part), ("小狗 🐾", 19))
        self.assertEqual(self.parts, ["小狗", " 🐾"])
        self.assertLessEqual(offsets[0], len(first))
        self.assertTrue(stream.closed)
        body = json.loads(self.open.call_args.args[0].data)
        self.assertIs(body["stream"], True)
        self.assertEqual(body["stream_options"], {"include_usage": True})
        self.assertEqual(body["messages"], MESSAGES)

    def test_chunked_http_split_inside_utf8(self):
        body = event("嗨🐶") + DONE
        boundary = body.index("🐶".encode()) + 1
        chunks = [body[:boundary], body[boundary:]]
        framed = b"".join(b"%x\r\n%s\r\n" % (len(data), data) for data in chunks)
        sock = Mock()
        sock.makefile.return_value = BufferedReader(BytesIO(
            b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n"
            b"Transfer-Encoding: chunked\r\n\r\n" + framed + b"0\r\n\r\n"))
        self.open.return_value = response = HTTPResponse(sock)
        response.begin()
        self.assertEqual(self.ask()[0], "嗨🐶")
        self.assertEqual(self.parts, ["嗨🐶"])

    def test_plain_response_and_no_usage(self):
        self.open.return_value = BytesIO(JSON_REPLY)
        self.assertEqual(self.ask(), ("OK", 7))
        self.assertEqual(self.parts, [])
        self.open.assert_called_once()
        self.open.return_value = BytesIO(event("晚安") + DONE)
        text, cost = self.ask()
        self.assertEqual(text, "晚安")
        self.assertGreaterEqual(cost, len("你好晚安".encode()))
        self.open.return_value = BytesIO(JSON_REPLY)
        self.assertEqual(self.client.chat(MESSAGES), ("OK", 7))
        self.assertNotIn("stream", json.loads(self.open.call_args.args[0].data))

    def test_interrupted_or_malformed_never_replays(self):
        for tail in (b"", b'data: {"error":{"message":"private"}}\n\n' + DONE,
                     b"data: private\n\n" + DONE, b"data: \xff\n\n" + DONE,
                     b'data: {"choices":[],"usage":{"total_tokens":-1}}\n\n' + DONE,
                     b'data: {"choices":[{"delta":{"content":["private"]}}]}\n\n' + DONE,
                     b":" + b"x" * (2 * 1024**2) + b"\n\n" + DONE):
            with self.subTest(tail=tail[:45]):
                self.open.reset_mock()
                self.parts.clear()
                self.open.return_value = stream = BytesIO(event("开始") + tail)
                with self.assertRaises(AIError) as error:
                    self.ask()
                self.assertNotIn("private", str(error.exception))
                self.assertEqual(self.parts, ["开始"])
                self.open.assert_called_once()
                self.assertTrue(stream.closed)

    def test_revocation(self):
        self.open.return_value = stream = BytesIO(event("一") + event("二") + DONE)
        with self.assertRaises(AIError):
            self.ask(allowed=lambda: not self.parts)
        self.assertEqual(self.parts, ["一"])
        self.assertTrue(stream.closed)
        with self.assertRaises(AIError):
            self.ask(allowed=lambda: False)
        self.open.assert_called_once()

    def test_only_explicit_stream_rejection_falls_back(self):
        def rejected(code, param):
            raw = json.dumps({"error": {"param": param, "message": "private"}}).encode()
            return HTTPError("", code, "private", {}, BytesIO(raw))

        self.open.side_effect = [rejected(400, "stream_options"), BytesIO(JSON_REPLY)]
        self.assertEqual(self.ask(), ("OK", 7))
        self.assertEqual(self.open.call_count, 2)
        self.assertNotIn("stream", json.loads(self.open.call_args.args[0].data))
        for code, param in ((401, "stream"), (400, "messages"), (503, "stream")):
            self.open.reset_mock()
            self.open.side_effect = rejected(code, param)
            with self.assertRaisesRegex(AIError, str(code) + "$"):
                self.ask()
            self.open.assert_called_once()

    def test_fallback_rechecks_dns(self):
        self.open.side_effect = HTTPError("", 422, "", {}, BytesIO(b'{"error":{"param":"stream"}}'))
        self.lookup.side_effect = [[(0, 0, 0, "", ("8.8.8.8", 443))], [(0, 0, 0, "", ("127.0.0.1", 443))]]
        with self.assertRaisesRegex(AIError, "已拒绝"):
            self.ask()
        self.open.assert_called_once()

    def test_disconnect(self):
        self.open.side_effect = OSError("private")
        with self.assertRaisesRegex(AIError, "检查网络"):
            self.ask()
        self.open.assert_called_once()


if __name__ == "__main__":
    unittest.main()
