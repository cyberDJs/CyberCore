import json
import os
import unittest
from unittest.mock import patch
from model import model, ModelError


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "ROOM_MODEL_ENABLED": "1", "ROOM_MODEL_KEY": "dummy",
            "ROOM_MODEL_NAME": "test", "ROOM_MODEL_URL": "https://example.invalid/v1/chat/completions",
        }, clear=True))
        self.conn = self.enterContext(patch("model.http.client.HTTPSConnection"))
        self.client = self.conn.return_value
        self.res = self.client.getresponse.return_value
        self.res.status = 200

    def test_answer(self):
        self.res.read.return_value = b'{"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":"ok"}}]}'
        self.assertEqual(model("hi", "Q1"), "ok")
        method, path, body, headers = self.client.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
        self.assertEqual(json.loads(body)["messages"][1]["content"], "hi")
        self.assertEqual(headers["X-Client-Request-Id"], "Q1")
        self.client.close.assert_called_once()

    def test_disabled(self):
        del os.environ["ROOM_MODEL_ENABLED"]
        self.assertRaises(ModelError, model, "hi", "Q1")
        self.conn.assert_not_called()

    def test_invalid_inputs(self):
        self.assertRaises(ModelError, model, "hi", "bad\r\n")
        os.environ["ROOM_MODEL_URL"] = "http://example.invalid/chat/completions"
        self.assertRaises(ModelError, model, "hi", "Q1")
        self.conn.assert_not_called()

    def test_no_redirect(self):
        self.res.status = 302
        self.assertRaises(ModelError, model, "hi", "Q1")
        self.client.request.assert_called_once()

    def test_invalid_responses(self):
        for raw in [b"{}", b"x"*262145, b'{"choices":[{"finish_reason":"length","message":{"role":"assistant","content":"partial"}}]}']:
            self.res.read.return_value = raw
            self.assertRaises(ModelError, model, "hi", "Q1")

    def test_timeout(self):
        self.client.request.side_effect = TimeoutError("dummy")
        with self.assertRaises(ModelError) as err:
            model("hi", "Q1")
        self.assertNotIn("dummy", str(err.exception))
        self.client.request.assert_called_once()
        self.client.close.assert_called_once()
