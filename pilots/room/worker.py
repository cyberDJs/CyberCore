"""One private socket per OS account. Network use requires explicit opt-in."""
import fcntl
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys
import time
from room import Agent
from model import model
from mcp_room import serve


class Guard:
    """Reserve before inference. Unknown outcomes require manual reconciliation."""
    def __init__(self, path, limit, infer=model):
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY, result TEXT)")
        self.limit, self.infer = limit, infer

    def cached_result(self, mid):
        row = self.db.execute("SELECT result FROM calls WHERE id=?", (mid,)).fetchone()
        return row[0] if row else None

    def __call__(self, text, mid):
        row = self.db.execute("SELECT result FROM calls WHERE id=?", (mid,)).fetchone()
        if row:
            if row[0] is None:
                raise RuntimeError("unresolved inference")
            return row[0]
        if self.db.execute("SELECT count(*) FROM calls").fetchone()[0] >= self.limit:
            raise RuntimeError("pilot limit")
        with self.db:
            self.db.execute("INSERT INTO calls VALUES (?, NULL)", (mid,))
        result = self.infer(text, mid)
        if len(result.encode()) > 4096:
            raise ValueError("answer too long")
        with self.db:
            self.db.execute("UPDATE calls SET result=? WHERE id=?", (result, mid))
        return result


def exchange(conn, obj):
    conn.sendall(json.dumps(obj).encode() + b"\n")


def read(conn):
    with conn.makefile("rb") as f:
        line = f.readline(65537)
        if len(line) > 65536 or not line.endswith(b"\n"):
            raise ValueError("frame")
        return json.loads(line)


class Client:
    def __init__(self, path):
        self.path = str(path)

    def invoke(self, op, arg):
        with socket.socket(socket.AF_UNIX) as c:
            c.settimeout(45)
            c.connect(self.path)
            exchange(c, [op, arg])
            return read(c)["value"]

    def ask(self, text):
        return self.invoke("ask", text)

    def answer(self, mid):
        return self.invoke("answer", mid)


def handle(conn, agent):
    with conn:
        conn.settimeout(2)
        try:
            frame = read(conn)
            if not isinstance(frame, list) or len(frame) != 2:
                return
            op, arg = frame
            if not isinstance(arg, str) or not arg.strip() or len(arg) > 4000:
                return
            action = {"ask": agent.ask, "answer": agent.answer}[op]
            exchange(conn, {"value": action(arg)})
        except Exception:
            print("local request failed", file=sys.stderr)


def run(root):
    env = os.environ
    if env.get("ROOM_LIVE") != "1" or env.get("ROOM_MODEL_ENABLED") != "1":
        raise SystemExit("Live worker disabled")
    from zulip_adapter import ZulipTransport
    lock = (root / "lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    me, peer = env["ROOM_ID"], env["ROOM_PEER"]
    ids = [int(env["ROOM_" + key]) for key in ("USER_ID","PEER_ID","STREAM_ID")]
    binding = [me, peer, env["ROOM_ORIGIN"], *ids, env["ROOM_TOPIC"]]
    config = root / "binding.json"
    if not config.exists():
        config.write_text(json.dumps(binding))
    if json.loads(config.read_text()) != binding:
        raise SystemExit("State belongs to a different route")
    transport = ZulipTransport(env["ROOM_ORIGIN"], env["ROOM_EMAIL"], env["ROOM_API_KEY"],
                               me, peer, *ids, env["ROOM_TOPIC"])
    guard = Guard(root / "calls.db", int(env.get("ROOM_MAX_CALLS", "0")))
    agent = Agent(str(root / "state.db"), me, peer, guard)
    with socket.socket(socket.AF_UNIX) as s:
        path = root / "room.sock"
        path.unlink(missing_ok=True)
        s.bind(str(path))
        s.listen(5)
        s.settimeout(1)
        due, delay = 0, 5
        while True:
            if time.monotonic() >= due:
                try:
                    statuses = transport.poll(agent)
                    agent.flush(transport)
                    if statuses:
                        print("poll", statuses, flush=True)
                    delay = 5
                except Exception as e:
                    delay = min(300, delay * 2)
                    print("paused", type(e).__name__, delay, file=sys.stderr)
                due = time.monotonic() + delay
            try:
                conn, _ = s.accept()
            except TimeoutError:
                continue
            handle(conn, agent)


if __name__ == "__main__":
    os.umask(0o077)
    root = Path(os.environ["ROOM_STATE"])
    if not root.is_absolute() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise SystemExit("Private state directory required")
    if sys.argv[1:] == ["mcp"]:
        serve(Client(root / "room.sock"))
    elif sys.argv[1:] == ["daemon"]:
        run(root)
    else:
        raise SystemExit("Usage: worker.py mcp|daemon")
