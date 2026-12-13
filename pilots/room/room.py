"""One private DB per identity. One pump and separate, thread-local IPC connections."""

import json
import re
import sqlite3
import time
from uuid import uuid4

TTL = 3600
FIELDS = {"sender", "recipient", "conversation_id", "message_id", "reply_to",
          "kind", "expires_at", "text"}


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("empty or invalid text")
    if len(value.encode("utf-8")) > 4096:
        raise ValueError("text exceeds 4096 UTF-8 bytes")
    return value


def _id(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{32}", value)


def _encode(envelope):
    return json.dumps(envelope, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


class Agent:
    def __init__(self, db_path, identity, peer, model, *, clock=time.time):
        if _text(identity) == _text(peer):
            raise ValueError("distinct identities required")
        self.identity, self.peer, self.model, self.clock = identity, peer, model, clock
        self.db = sqlite3.connect(db_path, isolation_level="IMMEDIATE")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS owner (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1), actor TEXT,
                peer TEXT, cursor INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS journal (
                mid TEXT PRIMARY KEY, cid TEXT, kind TEXT, payload TEXT,
                state TEXT, UNIQUE(cid, kind));
        """)
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO owner VALUES(1,?,?,0)", (identity, peer))
            bound = self.db.execute("SELECT actor,peer FROM owner").fetchone()
        if tuple(bound) != (identity, peer):
            self.close()
            raise ValueError("wrong identity for database")

    def close(self):
        self.db.close()

    @property
    def cursor(self):
        return self.db.execute("SELECT cursor FROM owner").fetchone()[0]

    def advance(self, cursor):
        """Call only after durable acceptance or explicit rejection of all prior rows."""
        if type(cursor) is not int or cursor < 0:
            raise ValueError("invalid cursor")
        with self.db:
            self.db.execute("UPDATE owner SET cursor = max(cursor, ?)", (cursor,))

    def _record(self, e, state):
        self.db.execute("INSERT INTO journal VALUES(?,?,?,?,?)",
                        (e["message_id"], e["conversation_id"], e["kind"], _encode(e), state))

    def _state(self, mid, state):
        self.db.execute("UPDATE journal SET state=? WHERE mid=?", (state, mid))

    def _outgoing(self, text, cid, expiry, parent=None):
        e = dict(sender=self.identity, recipient=self.peer, conversation_id=cid,
                 message_id=uuid4().hex, reply_to=parent, expires_at=expiry,
                 text=_text(text), kind="reply" if parent else "request")
        self._record(e, "outbox")
        return e["message_id"]

    def ask(self, text):
        with self.db:
            return self._outgoing(text, uuid4().hex, int(self.clock()) + TTL)

    def status(self, request_id):
        """Read a single outbound snapshot. Never expose peer work, text or transport data."""
        if not _id(request_id):
            raise ValueError("invalid request ID")
        row = self.db.execute(
            "SELECT state,payload FROM journal WHERE mid=? AND kind='request'",
            (request_id,)).fetchone()
        status = "unknown"
        if row:
            envelope = json.loads(row["payload"])
            if envelope["sender"] == self.identity:
                state = row["state"]
                if state in ("sending", "delivery_unknown"):
                    # Expiry cannot establish whether a lost acknowledgement hid delivery.
                    status = "uncertain"
                elif state == "closed":
                    status = "answered"
                elif state in ("outbox", "sent"):
                    if envelope["expires_at"] <= self.clock():
                        status = "expired"
                    else:
                        status = "queued" if state == "outbox" else "waiting"
                else:
                    status = "expired" if state == "expired" else "held"
        return {"request_id": request_id, "status": status}

    def answer(self, request_id):
        row = self.db.execute("""
            SELECT r.payload FROM journal q JOIN journal r ON r.cid=q.cid
            WHERE q.mid=? AND q.kind='request' AND r.kind='reply' AND r.state='completed'
        """, (request_id,)).fetchone()
        return json.loads(row[0])["text"] if row else None

    def receive(self, authenticated_sender, envelope):
        """The transport authenticates the account and checks channel/topic."""
        e = envelope
        if not isinstance(e, dict) or set(e) != FIELDS:
            return "rejected"
        cid, mid, parent = e["conversation_id"], e["message_id"], e["reply_to"]
        now = int(self.clock())
        if (authenticated_sender != self.peer or e["sender"] != self.peer
                or e["recipient"] != self.identity or not _id(mid) or not _id(cid)
                or e["kind"] not in ("request", "reply")
                or (parent is not None if e["kind"] == "request" else not _id(parent))
                or type(e["expires_at"]) is not int or not now < e["expires_at"] <= now + TTL):
            return "rejected"
        try:
            _text(e["text"])
        except ValueError:
            return "rejected"
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            prior = self.db.execute("SELECT payload FROM journal WHERE mid=?", (mid,)).fetchone()
            if prior:
                if prior[0] == _encode(e):
                    return "duplicate"
                original = json.loads(prior[0])
                if original["sender"] == self.peer and original["kind"] == "request":
                    self.db.execute("""
                        UPDATE journal SET state='held'
                        WHERE cid=? AND state IN ('queued','outbox','sending')
                    """, (original["conversation_id"],))
                return "conflict"
            request = self.db.execute(
                "SELECT * FROM journal WHERE cid=? AND kind='request'", (cid,)).fetchone()
            if e["kind"] == "request":
                if request:
                    return "rejected"
                self._record(e, "queued")
                return "queued"
            if (not request or request["mid"] != parent
                    or request["state"] not in ("sending", "sent")
                    or json.loads(request["payload"])["expires_at"] != e["expires_at"]):
                return "rejected"
            self._record(e, "completed")
            self._state(parent, "closed")
            return "completed"

    def held(self):
        """IDs requiring manual review after conflict or interrupted inference."""
        return [r[0] for r in self.db.execute(
            "SELECT mid FROM journal WHERE state IN ('held','inferring','delivery_unknown')")]

    def flush(self, transport, *, stop=None):
        """Drain durable work. Exceptions preserve pending work for a later invocation."""
        recover = getattr(type(self.model), "cached_result", None)
        if recover is not None:
            for row in self.db.execute("SELECT * FROM journal WHERE state='inferring'").fetchall():
                result = recover(self.model, row["mid"])
                if result is None:
                    continue
                expires = json.loads(row["payload"])["expires_at"]
                with self.db:
                    if expires <= self.clock():
                        self._state(row["mid"], "expired")
                    else:
                        self._outgoing(result, row["cid"], expires, row["mid"])
                        self._state(row["mid"], "handled")
        for row in self.db.execute("SELECT * FROM journal WHERE state='queued'").fetchall():
            if stop is not None and stop.is_set():
                return
            e = json.loads(row["payload"])
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                if e["expires_at"] <= self.clock():
                    self._state(row["mid"], "expired")
                    continue
                # Commit BEFORE a potentially billable operation. Never retry ambiguity.
                claimed = self.db.execute(
                    "UPDATE journal SET state='inferring' WHERE mid=? AND state='queued'",
                    (row["mid"],)).rowcount
            if not claimed:
                continue
            text = self.model(e["text"], row["mid"])
            with self.db:
                self._outgoing(text, row["cid"], e["expires_at"], row["mid"])
                self._state(row["mid"], "handled")
        unresolved = None
        for row in self.db.execute(
                "SELECT * FROM journal WHERE state IN ('outbox','sending')").fetchall():
            if stop is not None and stop.is_set():
                return
            e = json.loads(row["payload"])
            mid = row["mid"]
            if e["expires_at"] <= self.clock():
                state = "expired"
                if row["state"] == "sending":
                    state = "delivery_unknown"
                    try:
                        if transport.lookup(self.identity, mid) == e:
                            state = "sent"
                    except Exception:
                        pass  # retain uncertainty, never resend after expiry
                with self.db:
                    self._state(mid, state)
                continue
            if row["state"] == "sending":
                # None is reserved for *proven* absence. Unknown must raise.
                try:
                    found = transport.lookup(self.identity, mid)
                except Exception as exc:
                    unresolved = exc
                    continue
                if found is not None:
                    if found != e:
                        # Never overwrite or resend the disputed envelope.
                        with self.db:
                            self._state(mid, "held")
                        continue
                    with self.db:
                        self._state(mid, "sent")
                    continue
            if stop is not None and stop.is_set():
                return
            if hasattr(type(transport), "encode"):
                try:
                    transport.encode(e)
                except ValueError:
                    with self.db:
                        self._state(mid, "held")
                    continue
            with self.db:
                self._state(mid, "sending")
            transport.send(e)
            with self.db:
                self._state(mid, "sent")
        if unresolved is not None:
            raise unresolved
