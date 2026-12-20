"""Independent socket checks with an explicitly authenticated synthetic frontend."""

import json
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from cybercore.mcp import deepself_transport as wire
from cybercore.mcp.deepself_reader import PERSONAL, DeepSelfReader


class WireTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.task = {"project_id": 2, "id": 1, "title": "Synthetic"}
        self.upstream = Mock(return_value={"items": [self.task]})
        self.auth = Mock(return_value=PERSONAL)

    def read(self, request=wire.REQUEST, enabled=True):
        reader = DeepSelfReader(
            project_ids=frozenset({2}), enabled=enabled, call=self.upstream
        )
        with wire.private_listener(self.root, enabled=True) as server:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.settimeout(4)
                client.connect(server.getsockname())
                client.sendall(request)
                client.shutdown(socket.SHUT_WR)
                wire.serve_one(server, reader, authenticate=self.auth)
                return client.recv(4096)

    def test_scoped_read(self):
        self.assertEqual(json.loads(self.read()), {"items": [self.task], "total": 1})
        name, args = self.upstream.call_args.args
        self.assertEqual(name, "tasks_list")
        self.assertEqual(args["filter"], "done = false && project_id in 2")
        self.assertNotIn("Synthetic", (self.root / "audit.log").read_text())

    def test_errors_with_items(self):
        for flag in ({"error": "private"}, {"ok": False}, {"isError": True}):
            with self.subTest(flag=flag):
                self.upstream.return_value = {"items": [self.task], **flag}
                self.assertEqual(self.read(), wire.DENIED)

    def test_peer(self):
        with patch.object(wire, "_peer_uid", return_value=os.geteuid() + 1):
            self.assertEqual(self.read(), wire.DENIED)
        self.auth.assert_not_called()
        self.upstream.assert_not_called()

    def test_no_access(self):
        self.assertEqual(self.read(enabled=False), wire.DENIED)
        self.assertEqual(self.read(b"write\n"), wire.DENIED)
        self.assertEqual(self.read(wire.REQUEST + b"x"), wire.DENIED)
        self.auth.return_value = "chatgpt:eimy"
        self.assertEqual(self.read(), wire.DENIED)
        self.auth.side_effect = RuntimeError("sensitive")
        self.assertEqual(self.read(), wire.DENIED)
        self.upstream.assert_not_called()

    def test_scope_and_size(self):
        for change in ({"project_id": 3}, {"title": "x" * 262144}):
            self.upstream.return_value = {"items": [{**self.task, **change}]}
            self.assertEqual(self.read(), wire.DENIED)

    def test_audit_failure_after_read(self):
        with patch.object(wire, "_record", side_effect=[None, OSError(), None]):
            self.assertEqual(self.read(), wire.DENIED)
        self.upstream.assert_called_once()
