"""Local-only atomic CAS witness mock. Not rollback-resistant attestation."""
import sqlite3
from contextlib import closing
import tempfile
import threading
import unittest
from pathlib import Path

from evidence_anchor_candidate import GENESIS_TIP, propose_next_anchor, AnchorDecision
from witness_cas_candidate import append_if_current

RUN = "operator-run-0001"
RECEIPT = b'{"synthetic":true}'
SIGNATURE = b"x" * 64


class CASCandidateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "witness.db"

    def candidate(self, seq=0, tip=GENESIS_TIP, run=RUN):
        return propose_next_anchor(pinned_sequence=seq,pinned_tip=tip,
                                   receipt_bytes=RECEIPT,signature=SIGNATURE,run_id=run)

    def commit(self, seq=0, tip=GENESIS_TIP, run=RUN, proposal=None):
        return append_if_current(database=self.db,expected_sequence=seq,
                                 expected_tip=tip,
                                 candidate=proposal if proposal is not None
                                 else self.candidate(seq,tip,run),run_id=run)

    def test_first_commit_stays_hold(self):
        answer = self.commit()
        self.assertEqual(answer.verdict,"HOLD")
        self.assertEqual(answer.sequence,1)

    def test_replay_rejected(self):
        self.assertEqual(self.commit().verdict,"HOLD")
        self.assertEqual(self.commit().reason,"stale_or_forked_anchor")

    def test_second_proposal(self):
        first=self.commit()
        second=self.commit(first.sequence,first.tip,run="operator-run-0002")
        self.assertEqual(second.verdict,"HOLD")
        self.assertEqual(second.sequence,2)

    def test_same_run_different_sequence_rejected(self):
        first=self.commit()
        second=self.commit(first.sequence,first.tip,run=RUN)
        self.assertEqual(second.reason,"run_id_replayed")

    def test_forked_expected_tip_rejected(self):
        first=self.commit()
        self.assertEqual(self.commit(1,"a"*64,run="operator-run-0002").reason,
                         "stale_or_forked_anchor")

    def test_inconsistent_candidate_rejected_before_db(self):
        answer=self.commit(proposal=AnchorDecision("HOLD","candidate_checkpoint_requires_external_witness",1,"a"*64),
                           seq=1)
        self.assertEqual(answer.verdict,"REJECT")
        self.assertFalse(self.db.exists())

    def test_invalid_path_rejected(self):
        proposal=self.candidate()
        value=append_if_current(database=Path("relative.db"),expected_sequence=0,
                                expected_tip=GENESIS_TIP,candidate=proposal,run_id=RUN)
        self.assertEqual(value.reason,"invalid_database_path")

    def test_broken_database_rejected(self):
        self.db.write_bytes(b"not sqlite database")
        self.assertEqual(self.commit().reason,"witness_store_unavailable")

    def test_concurrent_same_checkpoint_only_one(self):
        barrier=threading.Barrier(6)
        results=[]
        guard=threading.Lock()
        def worker():
            barrier.wait(timeout=5)
            response=self.commit()
            with guard:
                results.append(response.verdict)
        threads=[threading.Thread(target=worker) for _ in range(6)]
        for t in threads:t.start()
        for t in threads:t.join(timeout=8)
        self.assertTrue(all(not t.is_alive() for t in threads))
        self.assertEqual(results.count("HOLD"),1)
        self.assertEqual(results.count("REJECT"),5)

    def test_db_owner_can_rewrite_history_is_not_secure(self):
        first=self.commit()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("DELETE FROM candidate_anchor")
            db.commit()
        # A local attacker who can rewrite SQLite can restart from genesis.
        # This is deliberately documented as the missing external witness gate.
        restarted=self.commit()
        self.assertEqual(restarted.verdict,"HOLD")
        self.assertEqual(restarted.tip,first.tip)


if __name__=="__main__":
    unittest.main()
