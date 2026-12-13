"""Authenticated startup barrier. No network calls."""
import unittest

import test_zulip
from zulip_adapter import DeliveryUnknown, ZulipTransport


class TestReadiness(unittest.TestCase):
    setUp = test_zulip.TestZulip.setUp
    api = test_zulip.TestZulip.api

    def tick(self, transport, agent):
        ready = transport.sync(agent)
        self.assertIs(type(ready), bool)
        if ready:
            agent.flush(transport)
        return ready

    def settle(self):
        for _ in range(5):
            self.tick(self.x, self.a)
            self.tick(self.y, self.b)

    def restart_a(self):
        self.x = ZulipTransport('https://example.invalid', 'a', 'test', 'A', 'B',
                                10, 20, 33, 'room', http=self.api(10))

    def test_late_peer_does_not_skip_first_application_message(self):
        request = self.a.ask('first')
        for _ in range(8):
            self.assertFalse(self.tick(self.x, self.a))
        self.assertEqual(len(self.rows), 1)
        self.assertGreater(self.a.cursor, 0)
        self.assertEqual(self.b.cursor, 0)
        self.assertFalse(self.tick(self.y, self.b))
        self.assertGreater(self.b.cursor, 0)
        self.settle()
        self.assertEqual(self.a.answer(request), 'B:first')
        self.assertEqual(len(self.rows), 6)  # two hellos, ack, final, request, reply
        self.settle()
        self.assertEqual(len(self.rows), 6)

    def test_restart_rejects_replayed_signals_and_recovers_pending(self):
        self.settle()
        old = list(self.rows)
        self.restart_a()
        request = self.a.ask('new')
        self.assertFalse(self.tick(self.x, self.a))
        for row in old:
            self.rows.append(dict(row, id=len(self.rows)+1))
        self.assertFalse(self.tick(self.x, self.a))
        self.settle()
        self.assertEqual(self.a.answer(request), 'B:new')
        n = len(self.rows)
        self.settle()
        self.assertEqual(len(self.rows), n)

    def test_spoof_edited_and_wrong_echo_do_not_unlock(self):
        self.assertFalse(self.tick(self.x, self.a))
        for override in ({'sender_id': 44}, {'last_edit_timestamp': 1},
                         {'subject': 'ROOM'}, {'sender_id': True}):
            self.y._signal('ack', self.x._session)
            self.rows[-1].update(override)
        self.y._signal('ack', '0'*32)
        self.y._signal('final', self.x._session)  # unsolicited final
        self.assertFalse(self.tick(self.x, self.a))
        self.assertEqual(len(self.rows), 7)
        with self.assertRaises(PermissionError):
            self.x.sync(self.b)

    def test_missing_ack_receipt_does_not_advance_peer_cursor(self):
        self.tick(self.x, self.a)
        self.tick(self.y, self.b)
        self.timeout = True
        with self.assertRaises(DeliveryUnknown):
            self.tick(self.x, self.a)
        self.assertLessEqual(self.a.cursor, self.rows[1]['id'])
        self.timeout = False
        self.settle()
        self.assertTrue(self.tick(self.x, self.a))
        self.assertTrue(self.tick(self.y, self.b))
        n = len(self.rows)
        self.settle()
        self.assertEqual(len(self.rows), n)

    def test_permanent_post_receipt_loss_does_not_repeat_control_frames(self):
        self.timeout = True
        for _ in range(10):
            for transport, agent in [(self.x, self.a), (self.y, self.b)]:
                try:
                    self.tick(transport, agent)
                except DeliveryUnknown:
                    pass
        self.assertTrue(self.tick(self.x, self.a))
        self.assertTrue(self.tick(self.y, self.b))
        self.assertEqual(len(self.rows), 4)
