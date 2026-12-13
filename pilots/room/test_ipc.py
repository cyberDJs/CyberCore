"""Private stream framing tests. No host socket or outbound network required."""

from contextlib import redirect_stderr
import io
import json
import unittest
from unittest.mock import Mock, patch

from worker import Client, handle, read


class Endpoint:
    def __init__(self, inbound=b""):
        self.inbound = inbound
        self.sent = b""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def settimeout(self, seconds):
        self.timeout = seconds

    def sendall(self, data):
        self.sent += data

    def makefile(self, mode):
        assert mode == "rb"
        return io.BytesIO(self.inbound)


class Loop(Endpoint):
    def __init__(self, agent):
        super().__init__()
        self.agent = agent

    def connect(self, path):
        self.path = path

    def sendall(self, data):
        super().sendall(data)
        server = Endpoint(data)
        handle(server, self.agent)
        self.inbound = server.sent


class IPCTest(unittest.TestCase):
    def test_client_server_escaped_newline_and_unicode(self):
        agent = Mock()
        agent.ask.return_value = "Q1"
        agent.answer.return_value = None
        client = Client("/private/room.sock")
        frames = [Loop(agent), Loop(agent)]
        with patch("worker.socket.socket", side_effect=frames):
            self.assertEqual(client.ask("Ahoj\nPříliš 🐝"), "Q1")
            self.assertIsNone(client.answer("Q1"))
        agent.ask.assert_called_once_with("Ahoj\nPříliš 🐝")
        agent.answer.assert_called_once_with("Q1")
        for frame in frames:
            self.assertEqual(frame.sent.count(b"\n"), 1)
            self.assertEqual(frame.path, "/private/room.sock")
            self.assertEqual(frame.timeout, 45)

    def test_frame_boundary(self):
        self.assertEqual(len(read(Endpoint(b'"' + b"x" * 65533 + b'"\n'))), 65533)
        for data in [b'"' + b"x" * 65534 + b'"\n', b"{}", b"", b"\xff\n", b"{\n"]:
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                read(Endpoint(data))

    def test_invalid_requests_never_dispatch(self):
        for obj in [
            [],
            ["ask"],
            ["ask", "x", "y"],
            {"ask": 0, "unexpected": 1},
            ["ask", ""],
            ["answer", 1],
            ["ask", "x" * 4001],
            ["flush", "x"],
        ]:
            agent = Mock()
            conn = Endpoint(json.dumps(obj).encode() + b"\n")
            with self.subTest(shape=str(obj)[:40]), redirect_stderr(io.StringIO()):
                handle(conn, agent)
                self.assertEqual(agent.mock_calls, [])
                self.assertEqual(conn.sent, b"")

    def test_one_request_per_connection(self):
        agent = Mock()
        agent.ask.return_value = "Q1"
        conn = Endpoint(b'["ask","one"]\n["ask","two"]\n')
        handle(conn, agent)
        agent.ask.assert_called_once_with("one")
        self.assertEqual(json.loads(conn.sent), {"value": "Q1"})
