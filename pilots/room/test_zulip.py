"""No sockets or external accounts. Both calls run against a simulated topic."""
import unittest
from room import Agent
from zulip_adapter import DeliveryUnknown, ZulipTransport


class TestZulip(unittest.TestCase):
    def setUp(self):
        self.rows = []
        self.timeout = False
        self.a = Agent(':memory:', 'A', 'B', lambda text, mid: 'A:' + text)
        self.b = Agent(':memory:', 'B', 'A', lambda text, mid: 'B:' + text)
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)
        self.x = ZulipTransport('https://example.invalid', 'a', 'test', 'A', 'B',
                                10, 20, 33, 'room', http=self.api(10))
        self.y = ZulipTransport('https://example.invalid', 'b', 'test', 'B', 'A',
                                20, 10, 33, 'room', http=self.api(20))

    def api(self, uid):
        def call(method, path, fields):
            if path == "/streams/33":
                return dict(result="success", stream=dict(stream_id=33, invite_only=True, is_web_public=False))
            if path == "/streams/33/members":
                return dict(result="success", subscribers=[10, 20])
            if path == '/users/me':
                return dict(result='success', user_id=uid)
            self.assertEqual(path, '/messages')
            if method == 'POST':
                self.rows.append(dict(id=len(self.rows)+1, type=fields['type'],
                                      sender_id=uid, stream_id=fields['to'],
                                      subject=fields['topic'], content=fields['content']))
                if self.timeout:
                    raise TimeoutError
                return dict(result='success', id=len(self.rows))
            self.assertEqual(fields['apply_markdown'], 'false')
            anchor = fields['anchor']
            rows = (self.rows[-fields['num_before']:] if anchor == 'newest'
                    else [r for r in self.rows if r['id'] > anchor][:fields['num_after']])
            return dict(result='success', messages=rows)
        return call

    def test_roundtrip(self):
        self.x.poll(self.a)
        self.y.poll(self.b)
        request = self.a.ask('kontrola')
        self.a.flush(self.x)
        self.assertEqual(self.x.poll(self.a), [])
        self.assertEqual(self.y.poll(self.b), ['queued'])
        self.b.flush(self.y)
        self.assertEqual(self.x.poll(self.a), ['completed'])
        self.assertEqual(self.a.answer(request), 'B:kontrola')
        self.assertEqual(self.y.poll(self.b), [])
        self.assertEqual(len(self.rows), 2)

    def test_timeout_after_delivery(self):
        self.a.ask('x')
        self.timeout = True
        with self.assertRaises(DeliveryUnknown):
            self.a.flush(self.x)
        self.a.flush(self.x)
        self.assertEqual(len(self.rows), 1)
        with self.assertRaises(DeliveryUnknown):
            self.x.lookup('A', 'missing')

    def test_no_historical_replay_or_spoofing(self):
        self.a.ask('old')
        self.a.flush(self.x)
        self.assertEqual(self.y.poll(self.b), [])
        self.rows.append(dict(self.rows[0], id=2, sender_id=50))
        self.rows.append(dict(self.rows[0], id=3, last_edit_timestamp=123))
        self.assertEqual(self.y.poll(self.b), [])
        self.b.flush(self.y)
        self.assertEqual(len(self.rows), 3)
        self.rows.append(dict(self.rows[0], id=4, subject='other'))
        cursor = self.b.cursor
        with self.assertRaises(DeliveryUnknown):
            self.y.poll(self.b)
        self.assertEqual(self.b.cursor, cursor)

    def test_wrong_account(self):
        self.x._http = self.api(20)
        with self.assertRaises(PermissionError):
            self.x.poll(self.a)
