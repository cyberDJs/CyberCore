"""CC187-07 / R4-01: distinguish a pre-expiry conflict from unknown delivery."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from room import Agent, TTL


class ReceiptExpiry(TestCase):
    def check_conflict(self, age, expected):
        clock = Mock(return_value=1800000000)
        wire = Mock()
        wire.send.side_effect = TimeoutError
        with TemporaryDirectory() as d:
            db = Path(d) / "state.db"
            with closing(Agent(db, "A", "B", None, clock=clock)) as agent:
                first = agent.ask("original")
                with self.assertRaises(TimeoutError):
                    agent.flush(wire)
            wire.lookup.return_value = dict(wire.send.call_args.args[0], text="changed")
            wire.send.side_effect = None
            clock.return_value += age
            with closing(Agent(db, "A", "B", None, clock=clock)) as agent:
                second = agent.ask("unrelated")
                agent.flush(wire)
                self.assertEqual(agent.status(second)["status"], "waiting")
            clock.return_value += 2
            with closing(Agent(db, "A", "B", None, clock=clock)) as agent:
                agent.flush(wire)
                self.assertEqual(agent.status(first)["status"], expected)
                self.assertEqual(agent.held(), [first])
            wire.lookup.assert_called_once_with("A", first)
            self.assertEqual([x.args[0]["message_id"] for x in wire.send.call_args_list],
                             [first, second])

    def test_before_expiry(self):
        self.check_conflict(TTL - 1, "held")

    def test_at_expiry(self):
        self.check_conflict(TTL, "uncertain")

    def test_after_expiry(self):
        self.check_conflict(TTL + 1, "uncertain")
