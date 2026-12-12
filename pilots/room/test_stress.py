"""Offline recovery at batch size 256 per agent. Run with pilot sources on PYTHONPATH."""

from collections import Counter
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from room import Agent
from worker import Guard


class Recovery(unittest.TestCase):
    def test_symmetric_recovery(self):
        batch = 256
        ids = ("A", "B")
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        wire, expected, calls, outages = [], {}, Counter(), set()
        agents, guards = {}, {}
        random = Random(187)
        restarts = 0

        def restart(actor):
            nonlocal restarts
            if actor in agents:
                restarts += 1
                agents[actor].close()
                guards[actor].db.close()

            def infer(text, key):
                calls[(actor, key)] += 1
                return actor + ":" + text

            guards[actor] = Guard(root / (actor + ".calls"), batch, infer)
            peer = "B" if actor == "A" else "A"
            agents[actor] = Agent(root / actor, actor, peer, guards[actor])

        class FaultWire:
            def send(self, envelope):
                wire.append(envelope)
                if len(wire) % 17 == 0:
                    raise TimeoutError("lost ack")

            def lookup(self, sender, mid):
                if mid not in outages:
                    outages.add(mid)
                    raise TimeoutError("temporary history outage")
                return next(e for e in wire if e["sender"] == sender and e["message_id"] == mid)

        bus = FaultWire()

        def drain(actor):
            for _ in range(100):
                try:
                    agents[actor].flush(bus)
                    return
                except TimeoutError:
                    restart(actor)
            self.fail("no progress")

        def close_agents():
            for agent in agents.values():
                agent.close()
            for guard in guards.values():
                guard.db.close()

        self.addCleanup(close_agents)
        for actor in ids:
            restart(actor)
            for i in range(batch):
                text = f"synthetic-{actor}-{i}"
                key = agents[actor].ask(text)
                expected[key] = (actor, agents[actor].peer, text)
            restart(actor)
            drain(actor)

        for phase, status in enumerate(("queued", "completed")):
            events = wire[2 * phase * batch :]
            self.assertEqual(len(events), 2 * batch)
            random.shuffle(events)
            for i, event in enumerate(events):
                target, sender = event["recipient"], event["sender"]
                agent = agents[target]
                self.assertEqual(agent.receive(sender, event), status)
                agent.advance(i + 1 + phase * 2 * batch)
                if i % 23 == 0:
                    cursor = agent.cursor
                    restart(target)
                    self.assertEqual(agents[target].cursor, cursor)
                self.assertEqual(agents[target].receive(sender, event), "duplicate")
            for actor in ids:
                restart(actor)
                drain(actor)

        self.assertEqual(len(wire), batch * 4)
        self.assertEqual(len({e["message_id"] for e in wire}), len(wire))
        self.assertEqual(calls, Counter((peer, key) for key, (_, peer, _) in expected.items()))
        for key, (actor, peer, text) in expected.items():
            self.assertEqual(agents[actor].answer(key), peer + ":" + text)
        for actor in ids:
            self.assertEqual(agents[actor].held(), [])
        self.assertEqual(len(outages), len(wire) // 17)
        print(
            f"requests={len(expected)} replies={len(expected)} duplicates={len(wire)} "
            f"model_calls={sum(calls.values())} lost_acks={len(outages)} "
            f"lookup_outages={len(outages)} reopenings={restarts}"
        )


if __name__ == "__main__":
    unittest.main()
