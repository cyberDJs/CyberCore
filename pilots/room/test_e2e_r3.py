"""Offline R3 integration. Only HTTP and model inference are synthetic."""

import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import mcp_room
import worker
from room import Agent
from zulip_adapter import ZulipTransport


class RoomExchange(unittest.TestCase):
    def endpoint(self, uid):
        def http(method, path, fields):
            if path == "/users/me":
                return dict(result="success", user_id=uid)
            if path == "/streams/33":
                return dict(result="success", stream=dict(
                    stream_id=33, invite_only=True, is_web_public=False))
            if path == "/streams/33/members":
                return dict(result="success", subscribers=[10, 20])
            self.assertEqual(path, "/messages")
            if method == "POST":
                self.rows.append(dict(
                    id=len(self.rows) + 1, type=fields["type"], sender_id=uid,
                    stream_id=fields["to"], subject=fields["topic"], content=fields["content"]))
                return dict(result="success", id=len(self.rows))
            self.assertEqual(method, "GET")
            anchor = fields["anchor"]
            if anchor == "newest":
                selected = self.rows[-fields["num_before"]:]
            else:
                selected = [r for r in self.rows if r["id"] > anchor][:fields["num_after"]]
            return dict(result="success", messages=selected, found_newest=True)
        return http

    def rpc(self, actor, name, **args):
        frames = [
            dict(id=1, method="initialize", params=dict(
                protocolVersion=mcp_room.VERSION, capabilities={},
                clientInfo=dict(name="offline", version="1"))),
            dict(method="notifications/initialized"),
            dict(id=2, method="tools/call", params=dict(name=name, arguments=args)),
        ]
        lines = "".join(json.dumps(dict(jsonrpc="2.0", **f)) + "\n" for f in frames)
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO(lines)), patch("sys.stdout", output):
            mcp_room.serve(self.agents[actor])
        init, response = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(init["result"]["protocolVersion"], mcp_room.VERSION)
        self.assertEqual(response["id"], 2)
        result = response["result"]
        self.assertFalse(result.get("isError"), result)
        return json.loads(result["content"][0]["text"])

    def pump(self, rounds):
        for _ in range(rounds):
            for actor in self.agents:
                worker.pump_once(self.agents[actor], self.links[actor])

    def test_two_directions_and_quiescence(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.rows, calls, self.agents, self.links = [], [], {}, {}
        for actor, peer, uid, other in [("A", "B", 10, 20), ("B", "A", 20, 10)]:
            def model(text, request_id, agent=actor):
                calls.append((agent, request_id))
                return agent + ":" + text
            self.agents[actor] = Agent(folder / (actor + ".sqlite"), actor, peer, model)
            self.addCleanup(self.agents[actor].close)
            self.links[actor] = ZulipTransport(
                "https://example.invalid", actor, "fake", actor, peer,
                uid, other, 33, "room", http=self.endpoint(uid))

        expected = []
        for actor, peer in [("A", "B"), ("B", "A")]:
            question = "Kontrola " + actor
            mid = self.rpc(actor, "ask", text=question)["request_id"]
            expected.append((peer, mid))
            self.assertEqual(self.rpc(actor, "status", request_id=mid)["status"], "queued")
            self.assertIsNone(self.rpc(actor, "answer", request_id=mid)["answer"])
            if actor == "A":
                self.assertFalse(worker.pump_once(self.agents[actor], self.links[actor]))
                self.assertEqual(self.rpc(actor, "status", request_id=mid)["status"], "queued")
            self.pump(8)
            self.assertEqual(self.rpc(actor, "answer", request_id=mid)["answer"],
                             peer + ":" + question)
            self.assertEqual(self.rpc(actor, "status", request_id=mid)["status"], "answered")
        count = len(self.rows)
        self.pump(10)
        self.assertEqual(len(self.rows), count)
        self.assertEqual(calls, expected)
        decoded = [json.loads(base64.urlsafe_b64decode(r["content"].split(".", 1)[1]))
                   for r in self.rows]
        data = [e for e in decoded if "control" not in e]
        self.assertEqual([e["kind"] for e in data], ["request", "reply"] * 2)
        for req, reply in zip(data[::2], data[1::2]):
            self.assertEqual(req["message_id"], reply["reply_to"])
            self.assertEqual(req["conversation_id"], reply["conversation_id"])
