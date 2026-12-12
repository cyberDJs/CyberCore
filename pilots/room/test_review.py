"""Cross-agent behavioral review. Uses temporary state and an in-memory wire only."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from room import Agent


class Wire:
    def __init__(self):
        self.events = []

    def send(self, envelope):
        self.events.append(deepcopy(envelope))

    def lookup(self, sender, message_id):
        return next((deepcopy(e) for e in self.events
                     if (e['sender'], e['message_id']) == (sender, message_id)), None)


class Review(unittest.TestCase):
    def setUp(self):
        state = TemporaryDirectory()
        self.addCleanup(state.cleanup)
        self.root = Path(state.name)
        self.calls = []
        self.wire = Wire()
        self.a = self.worker('A', 'B')
        self.b = self.worker('B', 'A')
        self.addCleanup(lambda: self.a.close())
        self.addCleanup(lambda: self.b.close())

    def worker(self, identity, peer):
        def model(text, request_id):
            self.calls.append((identity, request_id))
            return f'{identity} reviewed {text}'
        return Agent(str(self.root / f'{identity}.sqlite'), identity, peer, model)

    def send_question(self):
        q = self.a.ask('one')
        self.a.flush(self.wire)
        return q, self.wire.events[-1]

    def test_crossed_requests_reverse_reply_order(self):
        q1, first = self.send_question()
        q2 = self.b.ask('two')
        self.b.flush(self.wire)
        second = self.wire.events[-1]
        self.assertEqual(self.b.receive('A', first), 'queued')
        self.assertEqual(self.a.receive('B', second), 'queued')
        self.a.flush(self.wire)
        self.b.flush(self.wire)
        self.assertEqual(len(self.wire.events), 4)
        for event in reversed(self.wire.events[2:]):
            to = {'A': self.a, 'B': self.b}[event['recipient']]
            self.assertEqual(to.receive(event['sender'], event), 'completed')
        self.assertEqual(self.a.answer(q1), 'B reviewed one')
        self.assertEqual(self.b.answer(q2), 'A reviewed two')
        self.assertCountEqual(self.calls, [('A', q2), ('B', q1)])
        self.a.flush(self.wire)
        self.b.flush(self.wire)
        self.assertEqual(len(self.wire.events), 4)

    def test_identity_checks_do_not_consume_original(self):
        q, event = self.send_question()
        for authenticated, data in [
            ('B', event), ('unrelated', event),
            ('A', dict(event, sender='B')), ('A', dict(event, recipient='A')),
        ]:
            with self.subTest(authenticated=authenticated, data=data):
                self.assertEqual(self.b.receive(authenticated, data), 'rejected')
        self.b.flush(self.wire)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.b.receive('A', event), 'queued')
        self.b.flush(self.wire)
        self.assertEqual(self.calls, [('B', q)])

    def test_bad_field_types_and_expiry_do_not_dispatch(self):
        _, event = self.send_question()
        invalid = {'recipient': None, 'sender': ['A'], 'text': 20, 'kind': ['request'],
                   'expires_at': True, 'message_id': {}, 'conversation_id': 3,
                   'reply_to': uuid4().hex}
        for field, value in invalid.items():
            with self.subTest(field=field):
                bad = dict(event)
                bad[field] = value
                self.assertEqual(self.b.receive('A', bad), 'rejected')
        self.assertEqual(self.b.receive('A', dict(event, expires_at=1)), 'rejected')
        self.b.flush(self.wire)
        self.assertEqual(self.calls, [])
        self.assertEqual(len(self.wire.events), 1)

    def test_conflicting_replay_holds_unprocessed_request(self):
        _, event = self.send_question()
        self.assertEqual(self.b.receive('A', event), 'queued')
        self.assertEqual(self.b.receive('A', dict(event, text='different')), 'conflict')
        self.b.close()
        self.b = self.worker('B', 'A')
        self.b.flush(self.wire)
        self.assertEqual(self.calls, [])
        self.assertEqual(len(self.wire.events), 1)

    def test_lost_ack_then_lookup_outage_does_not_resend(self):
        class LostAck(Wire):
            def send(self, envelope):
                super().send(envelope)
                raise TimeoutError('No confirmation received')

            def lookup(self, sender, message_id):
                raise ConnectionError('History unavailable')

        q, event = self.send_question()
        self.b.receive('A', event)
        outage = LostAck()
        with self.assertRaises(TimeoutError):
            self.b.flush(outage)
        self.b.close()
        self.b = self.worker('B', 'A')
        with self.assertRaises(ConnectionError):
            self.b.flush(outage)
        self.assertEqual(len(outage.events), 1)
        self.wire.events.extend(outage.events)
        self.b.flush(self.wire)
        self.assertEqual(len(self.wire.events), 2)
        self.assertEqual(self.calls, [('B', q)])
        self.assertEqual(self.a.receive('B', self.wire.events[-1]), 'completed')
        self.assertEqual(self.a.answer(q), 'B reviewed one')

    def test_unrelated_reply_cannot_close_request(self):
        q, event = self.send_question()
        self.b.receive('A', event)
        self.b.flush(self.wire)
        reply = self.wire.events[-1]
        for field in ('reply_to', 'conversation_id'):
            wrong = dict(reply, message_id=uuid4().hex)
            wrong[field] = uuid4().hex
            self.assertEqual(self.a.receive('B', wrong), 'rejected')
            self.assertIsNone(self.a.answer(q))
        self.assertEqual(self.a.receive('B', reply), 'completed')
        self.assertEqual(self.a.answer(q), 'B reviewed one')
        self.assertEqual(self.a.receive('B', dict(reply, message_id=uuid4().hex,
                                                  text='overwrite')), 'rejected')
        self.assertEqual(self.a.answer(q), 'B reviewed one')

    def test_restart_after_accept_before_model_and_again_after_send(self):
        q, event = self.send_question()
        self.assertEqual(self.b.receive('A', event), 'queued')
        self.b.advance(17)
        self.b.close()
        self.b = self.worker('B', 'A')
        self.assertEqual(self.b.cursor, 17)
        self.b.flush(self.wire)
        self.assertEqual(self.calls, [('B', q)])
        self.b.close()
        self.b = self.worker('B', 'A')
        self.assertEqual(self.b.receive('A', event), 'duplicate')
        self.assertEqual(self.b.receive('A', dict(event, text='different')), 'conflict')
        self.b.flush(self.wire)
        self.assertEqual(len(self.wire.events), 2)
        self.assertEqual(self.calls, [('B', q)])
        self.assertEqual(self.a.receive('B', self.wire.events[-1]), 'completed')
        self.assertEqual(self.a.answer(q), 'B reviewed one')


if __name__ == '__main__':
    unittest.main()
