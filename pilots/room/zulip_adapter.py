"""One private channel/topic and authenticated account per adapter.

Zulip REST transport, not an MCP server. Call poll before enabling send for
both agents. Use a fresh DB for each account/channel/topic binding. A zero
cursor starts at the current tip. Persisted cursors encode Zulip ID + 1.
A missing send receipt is never retried based on a partial history.
"""
import base64
import http.client
import json
from urllib.parse import urlencode, urlsplit


class DeliveryUnknown(RuntimeError):
    """Stop delivery and reconcile manually when proof is unavailable."""


class ZulipTransport:
    def __init__(self, origin, email, api_key, identity, peer, user_id, peer_id,
                 stream_id, topic, *, http=None):
        url = urlsplit(origin)
        if (url.scheme != 'https' or not url.hostname or url.username is not None
                or url.path not in ('', '/') or url.query or url.fragment
                or not all(type(v) is int and v > 0 for v in (user_id, peer_id, stream_id))
                or peer_id == user_id or peer == identity
                or not all((identity, peer, topic.strip(), email, api_key)) or ':' in email):
            raise ValueError('invalid Zulip binding')
        self.url = url
        self._auth = 'Basic ' + base64.b64encode(f'{email}:{api_key}'.encode()).decode()
        self.identity, self.peer = identity, peer
        self.user_id, self.peer_id = user_id, peer_id
        self.stream_id, self.topic = stream_id, topic
        self._http = http or self._https

    def _https(self, method, path, fields):
        # Direct TLS connection, no redirects and no automatic POST retries.
        conn = http.client.HTTPSConnection(self.url.hostname, self.url.port, timeout=10)
        try:
            headers = {'Authorization': self._auth, 'User-Agent': 'CyberDJsRoom/0.4'}
            data = urlencode(fields)
            body = None
            if method == 'POST':
                headers['Content-Type'] = 'application/x-www-form-urlencoded'
                body = data
            elif data:
                path += '?' + data
            conn.request(method, '/api/v1' + path, body=body, headers=headers)
            response = conn.getresponse()
            if response.status != 200:
                raise DeliveryUnknown(f'Zulip HTTP {response.status}')
            raw = response.read(4_000_001)
            if len(raw) > 4_000_000:
                raise DeliveryUnknown('oversize response')
            return json.loads(raw)
        finally:
            conn.close()

    def _call(self, method, path, **fields):
        try:
            result = self._http(method, path, fields)
        except (OSError, ValueError, http.client.HTTPException, RecursionError):
            raise DeliveryUnknown('Zulip response unavailable') from None
        if not isinstance(result, dict) or result.get('result') != 'success':
            raise DeliveryUnknown('Zulip rejected request')
        return result

    def _verify(self):
        uid = self._call('GET', '/users/me').get('user_id')
        if type(uid) is not int or uid != self.user_id:
            raise PermissionError('account mismatch')

        path = f"/streams/{self.stream_id}"
        stream = self._call("GET", path).get("stream")
        if (not isinstance(stream, dict)
                or type(stream.get("stream_id")) is not int
                or stream["stream_id"] != self.stream_id
                or stream.get("invite_only") is not True
                or stream.get("is_web_public") is not False):
            raise PermissionError("private channel required")
        members = self._call("GET", path + "/members").get("subscribers")
        if (not isinstance(members, list) or len(members) != 2
                or any(type(i) is not int for i in members)
                or set(members) != {self.user_id, self.peer_id}):
            raise PermissionError("unexpected channel membership")

    def encode(self, envelope):
        if envelope.get('sender') != self.identity or envelope.get('recipient') != self.peer:
            raise PermissionError('wrong route')
        content = 'CDJR1.' + base64.urlsafe_b64encode(
            json.dumps(envelope, ensure_ascii=False, separators=(',', ':'),
                       allow_nan=False).encode()).decode()
        if len(content) > 10000:
            raise ValueError('oversize envelope')
        return content

    def send(self, envelope):
        content = self.encode(envelope)
        self._verify()
        mid = self._call('POST', '/messages', type='stream', to=self.stream_id,
                         topic=self.topic, content=content).get('id')
        if type(mid) is not int or mid <= 0:
            raise DeliveryUnknown('missing receipt')

    def _page(self, anchor, before, after):
        self._verify()
        narrow = [{'operator': 'stream', 'operand': self.stream_id},
                  {'operator': 'topic', 'operand': self.topic}]
        rows = self._call('GET', '/messages', narrow=json.dumps(narrow), anchor=anchor,
                          include_anchor='false', num_before=before, num_after=after,
                          apply_markdown='false').get('messages')
        if not isinstance(rows, list):
            raise DeliveryUnknown('missing history')
        last = 0 if anchor == 'newest' else anchor
        for row in rows:
            if (not isinstance(row, dict) or type(row.get('id')) is not int
                    or row['id'] <= last or row.get('type') != 'stream'
                    or type(row.get('stream_id')) is not int
                    or row['stream_id'] != self.stream_id or not isinstance(row.get('subject'), str)
                    or row['subject'].casefold() != self.topic.casefold()):
                raise DeliveryUnknown('invalid history scope or ordering')
            last = row['id']
        return rows

    def _decode(self, row, uid):
        if row.get('subject') != self.topic:
            return None
        data = row.get('content')
        if (type(row.get('sender_id')) is not int or row['sender_id'] != uid
                or row.get('last_edit_timestamp') is not None
                or not isinstance(data, str) or not data.startswith('CDJR1.')
                or len(data) > 10000):
            return None
        try:
            value = json.loads(base64.b64decode(data[6:], altchars=b'-_', validate=True))
        except (ValueError, RecursionError):
            return None
        return value if isinstance(value, dict) else None

    def lookup(self, sender, message_id):
        if sender != self.identity:
            raise PermissionError('wrong sender')
        matches = []
        for row in self._page('newest', 100, 0):
            env = self._decode(row, self.user_id)
            if env and env.get('sender') == sender and env.get('message_id') == message_id:
                matches.append(env)
        if len(matches) != 1:
            raise DeliveryUnknown('no unique proof in last 100 messages')
        return matches[0]

    def poll(self, agent):
        if agent.cursor == 0:
            rows = self._page('newest', 1, 0)
            agent.advance(1 + (rows[-1]['id'] if rows else 0))
            return []
        outcomes = []
        for row in self._page(agent.cursor - 1, 0, 50):
            env = self._decode(row, self.peer_id)
            if env is not None:
                outcomes.append(agent.receive(self.peer, env))
            agent.advance(row['id'] + 1)
        return outcomes
