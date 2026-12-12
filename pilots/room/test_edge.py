import unittest
import test_zulip
from zulip_adapter import DeliveryUnknown


class Edges(unittest.TestCase):
    setUp = test_zulip.TestZulip.setUp
    api = test_zulip.TestZulip.api

    def test_pagination(self):
        self.y.poll(self.b)
        for i in range(52):
            self.a.ask(str(i))
        self.a.flush(self.x)
        self.assertEqual(self.y.poll(self.b), ["queued"] * 50)
        self.assertEqual(self.y.poll(self.b), ["queued"] * 2)
        self.assertEqual(self.y.poll(self.b), [])

    def test_duplicate_receipts(self):
        mid = self.a.ask("ok")
        self.a.flush(self.x)
        self.rows.append(dict(self.rows[0], id=2))
        with self.assertRaises(DeliveryUnknown):
            self.x.lookup("A", mid)

    def test_unordered_page(self):
        self.y.poll(self.b)
        self.a.ask("one")
        self.a.ask("two")
        self.a.flush(self.x)
        self.rows.reverse()
        with self.assertRaises(DeliveryUnknown):
            self.y.poll(self.b)
        self.assertEqual(self.b.cursor, 1)

    def test_bad_wire_then_good(self):
        self.y.poll(self.b)
        self.a.ask("ok")
        self.a.flush(self.x)
        self.rows.insert(0, dict(self.rows[0], content="CDJR1.!!"))
        self.rows[1]["id"] = 2
        self.assertEqual(self.y.poll(self.b), ["queued"])

    def test_unsendable_input_must_not_stall_other_requests(self):
        try:
            self.a.ask('"' * 4000)
            self.a.flush(self.x)
        except ValueError:
            pass
        self.a.ask("next")
        self.a.flush(self.x)
        self.assertGreaterEqual(len(self.rows), 1)

    def test_topic_case_variant(self):
        self.y.poll(self.b)
        self.a.ask("ok")
        self.a.flush(self.x)
        self.rows.insert(0, dict(self.rows[0], sender_id=99, subject="ROOM"))
        self.rows[1]["id"] = 2
        self.assertEqual(self.y.poll(self.b), ["queued"])

    def test_private_channel_and_exact_membership(self):
        for key, value in [("invite_only", False), ("is_web_public", True),
                           ("subscribers", [10,20,30]), ("subscribers", None)]:
            def restricted(method, path, fields):
                self.assertEqual(method, "GET")
                result = self.api(10)(method, path, fields)
                if "stream" in result and key != "subscribers":
                    result["stream"][key] = value
                if "subscribers" in result:
                    result["subscribers"] = value
                return result
            self.x._http = restricted
            with self.assertRaises(PermissionError):
                self.x.send({"sender":"A", "recipient":"B"})
        self.assertEqual(self.rows, [])
