"""Two real Python processes and MCP pipes. Shared SQLite emulates only Zulip."""

import json
from pathlib import Path
import select
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing

from mcp_room import serve
from room import Agent
from test_mcp import START, msg
from worker import pump_loop
from zulip_adapter import ZulipTransport


def child(root, actor):
    uid, peer = (10, "B") if actor == "A" else (20, "A")
    home = root / actor
    home.mkdir(exist_ok=True)

    def http(method, path, fields):
        if path == "/users/me":
            return dict(result="success", user_id=uid)
        if path == "/streams/33":
            return dict(
                result="success", stream=dict(stream_id=33, invite_only=True, is_web_public=False)
            )
        if path == "/streams/33/members":
            return dict(result="success", subscribers=[10, 20])
        assert path == "/messages"
        with closing(sqlite3.connect(root / "wire")) as db, db:
            if method == "POST":
                cursor = db.execute(
                    "INSERT INTO wire(sender, content) VALUES (?,?)", (uid, fields["content"])
                )
                return dict(result="success", id=cursor.lastrowid)
            anchor = fields["anchor"]
            if anchor == "newest":
                rows = db.execute(
                    "SELECT * FROM wire ORDER BY id DESC LIMIT ?", (fields["num_before"],)
                ).fetchall()[::-1]
            else:
                rows = db.execute(
                    "SELECT * FROM wire WHERE id>? ORDER BY id LIMIT ?",
                    (anchor, fields["num_after"]),
                ).fetchall()
            return dict(
                result="success",
                messages=[
                    dict(id=i, sender_id=u, type="stream", stream_id=33, subject="room", content=c)
                    for i, u, c in rows
                ],
            )

    def infer(text, mid):
        if actor == "B":
            (root / "inference").touch()
            until = time.monotonic() + 5
            while not (root / "release").exists():
                if time.monotonic() > until:
                    raise TimeoutError
                time.sleep(0.01)
        return actor + ":" + text

    transport = ZulipTransport(
        "https://test.invalid", "test", "test", actor, peer, uid, 30 - uid, 33, "room", http=http
    )
    stop = threading.Event()
    with closing(Agent(home / "state.db", actor, peer, None)) as ipc:
        thread = threading.Thread(
            target=pump_loop,
            args=(home, actor, peer, transport, 3, stop),
            kwargs=dict(infer=infer, interval=0.02),
        )
        thread.start()
        try:
            serve(ipc)
        finally:
            stop.set()
            thread.join(3)


class Processes(unittest.TestCase):
    def start_agent(self, actor):
        p = subprocess.Popen(
            [sys.executable, "-B", __file__, str(self.root), actor],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            env={},
        )
        self.addCleanup(self.finish, p)
        p.stdin.write("\n".join(START) + "\n")
        p.stdin.flush()
        self.assertIn("result", self.read(p))
        return p

    def finish(self, p):
        if p.stdin.closed:
            return
        p.stdin.close()
        try:
            self.assertEqual(p.wait(4), 0)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
            p.stdout.close()

    def read(self, p):
        self.assertTrue(select.select([p.stdout], [], [], 3)[0], "MCP stalled")
        return json.loads(p.stdout.readline())

    def call(self, p, name, value):
        self.seq += 1
        args = {"text" if name == "ask" else "request_id": value}
        p.stdin.write(msg("tools/call", self.seq, name=name, arguments=args) + "\n")
        p.stdin.flush()
        frame = self.read(p)
        self.assertEqual(frame["id"], self.seq)
        self.assertFalse(frame["result"].get("isError"))
        return json.loads(frame["result"]["content"][0]["text"])

    def until(self, condition):
        until = time.monotonic() + 5
        while not condition():
            self.assertLess(time.monotonic(), until)
            time.sleep(0.02)

    def test_two_processes_delayed_peer_slow_inference_and_restart(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.seq = 10
        db = sqlite3.connect(self.root / "wire")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE wire(id INTEGER PRIMARY KEY,sender INTEGER,content TEXT)")
        a = self.start_agent("A")
        qa = self.call(a, "ask", "one")["request_id"]

        def count():
            return db.execute("SELECT count(*) FROM wire").fetchone()[0]

        self.until(lambda: count() == 1)
        self.assertEqual(self.call(a, "status", qa)["status"], "queued")
        b = self.start_agent("B")
        self.until(lambda: (self.root / "inference").exists())
        qb = self.call(b, "ask", "two")["request_id"]
        self.assertEqual(self.call(b, "status", qb)["status"], "queued")
        (self.root / "release").touch()
        for p, q, v in [(a, qa, "B:one"), (b, qb, "A:two")]:
            self.until(lambda: self.call(p, "status", q)["status"] == "answered")
            self.assertEqual(self.call(p, "answer", q)["answer"], v)
        self.assertEqual(count(), 8)
        self.finish(b)
        b = self.start_agent("B")
        self.until(lambda: count() >= 11)
        self.assertEqual(self.call(b, "answer", qb)["answer"], "A:two")
        time.sleep(0.15)
        self.assertEqual(count(), 11)
        for actor in ("A", "B"):
            with closing(sqlite3.connect(self.root / actor / "calls.db")) as calls:
                self.assertEqual(calls.execute("SELECT count(*) FROM calls").fetchone()[0], 1)


if __name__ == "__main__":
    child(Path(sys.argv[1]), sys.argv[2])
