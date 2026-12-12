import io
from contextlib import nullcontext
from unittest.mock import patch
from mcp_room import serve
import socket
import subprocess
import sys
import tempfile
import json
import unittest
from pathlib import Path
from unittest.mock import Mock
from worker import Guard, handle
from room import Agent
from test_mcp import START, ASK, msg
from zulip_adapter import ZulipTransport


class WorkerTest(unittest.TestCase):
    def test_limit_and_uncertainty(self):
        infer = Mock(side_effect=[TimeoutError(), "OK"])
        g = Guard(":memory:", 2, infer)
        self.addCleanup(g.db.close)
        with self.assertRaises(TimeoutError):
            g("q","1")
        with self.assertRaises(RuntimeError):
            g("q","1")
        for _ in range(2):
            self.assertEqual(g("q","2"),"OK")
        with self.assertRaises(RuntimeError):
            g("q","3")
        self.assertEqual(infer.call_count, 2)

    def test_stdio_socket_zulip_roundtrip(self):
        try:
            server = socket.socket(socket.AF_UNIX)
        except PermissionError:
            self.skipTest("AF_UNIX forbidden by execution environment")
        self.roundtrip(server)

    def test_stdio_direct_zulip_roundtrip(self):
        self.roundtrip(None)

    def roundtrip(self, server):
        rows = []
        def transport(uid, me, peer):
            def http(method, path, fields):
                if path == "/streams/52":
                    return dict(result="success", stream=dict(stream_id=52, invite_only=True, is_web_public=False))
                if path == "/streams/52/members":
                    return dict(result="success", subscribers=[1, 2])
                if path == "/users/me":
                    return dict(result="success", user_id=uid)
                if method == "POST":
                    rows.append(dict(id=10+len(rows), sender_id=uid, type="stream",
                                     stream_id=52, subject="test", content=fields["content"]))
                    return dict(result="success", id=rows[-1]["id"])
                anchor = fields["anchor"]
                batch = rows[-1:] if anchor == "newest" else [r for r in rows if r["id"] > anchor]
                return dict(result="success", messages=batch)
            return ZulipTransport("https://test.invalid","x","y",me,peer,uid,3-uid,52,"test",http=http)

        with tempfile.TemporaryDirectory() as d, (server or nullcontext()) as server:
            if server:
                server.settimeout(5)
                server.bind(d+"/room.sock")
                server.listen()
            a = Agent(d+"/a","A","B",Mock(side_effect=AssertionError))
            b = Agent(d+"/b","B","A",Mock(return_value="OK"))
            self.addCleanup(a.close)
            self.addCleanup(b.close)
            x, y = transport(1,"A","B"), transport(2,"B","A")
            x.poll(a)
            y.poll(b)
            def mcp(frame):
                if server is None:
                    with patch("sys.stdin",io.StringIO("\n".join(START+[frame]))), patch("sys.stdout",io.StringIO()) as buf:
                        serve(a)
                        return json.loads(json.loads(buf.getvalue().splitlines()[-1])["result"]["content"][0]["text"])
                with subprocess.Popen([sys.executable,str(Path(__file__).with_name("worker.py")),"mcp"],
                        env={"ROOM_STATE":d},stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as p:
                    p.stdin.write("\n".join(START+[frame])+"\n")
                    p.stdin.flush()
                    try:
                        handle(server.accept()[0],a)
                        out,_ = p.communicate(timeout=5)
                    finally:
                        if p.poll() is None:
                            p.kill()
                    return json.loads(json.loads(out.splitlines()[-1])["result"]["content"][0]["text"])
            rid = mcp(ASK)["request_id"]
            a.flush(x)
            y.poll(b)
            b.flush(y)
            x.poll(a)
            a.flush(x)
            self.assertEqual(mcp(msg("tools/call",5,name="answer",arguments={"request_id":rid})),{"answer":"OK"})
            self.assertEqual(len(rows),2)
            b.model.assert_called_once()
