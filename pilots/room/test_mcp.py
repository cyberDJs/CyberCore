import io
import json
import unittest
from unittest.mock import Mock, patch
from mcp_room import serve, VERSION


def msg(method, rid=1, **params):
    return json.dumps(dict(jsonrpc="2.0", method=method, params=params, **({} if rid is None else {"id": rid})))


START = [msg("initialize", protocolVersion=VERSION, capabilities={}, clientInfo={"name":"local","version":"1"}),
         msg("notifications/initialized", None)]
ASK = msg("tools/call", 4, name="ask", arguments={"text": "test"})


class TestMCP(unittest.TestCase):
    def exchange(self, *frames):
        self.agent = Mock()
        self.agent.ask.return_value = "Q1"
        self.agent.answer.return_value = "ok"
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO("\n".join(frames))), patch("sys.stdout", output):
            serve(self.agent)
        return [json.loads(row) for row in output.getvalue().splitlines()]

    def test_roundtrip(self):
        init, listing, queued, answer = self.exchange(*START, msg("tools/list", 2), ASK,
            msg("tools/call", 5, name="answer", arguments={"request_id":"Q1"}))
        self.assertEqual(init["result"]["protocolVersion"], VERSION)
        self.assertEqual([x["name"] for x in listing["result"]["tools"]], ["ask","answer"])
        self.assertEqual(queued["id"], 4)
        self.assertEqual(json.loads(queued["result"]["content"][0]["text"]), {"request_id":"Q1"})
        self.assertEqual(json.loads(answer["result"]["content"][0]["text"]), {"answer":"ok"})
        self.agent.ask.assert_called_once_with("test")
        self.agent.answer.assert_called_once_with("Q1")

    def test_reject(self):
        rows = self.exchange(ASK, *START, msg("tools/call", None, name="ask", arguments={"text":"x"}),
            msg("tools/call", 6, name="ask", arguments={"text":"x","recipient":"C"}),
            msg("tools/call", 7, name="flush", arguments={}), "x"*70000, "{", msg("ping", 9))
        self.assertEqual([r["error"]["code"] for r in rows if "error" in r], [-32002,-32602,-32602,-32700,-32700])
        self.assertEqual(rows[-1]["id"], 9)
        self.agent.ask.assert_not_called()
        self.agent.flush.assert_not_called()
