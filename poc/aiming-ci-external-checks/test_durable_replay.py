"""Synthetic offline tests for transactional webhook delivery reservation."""

import concurrent.futures
import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path

from durable_replay import DurableReplayStore, ReplayStoreUnavailable

ID = "00000000-0000-4000-8000-000000000001"
ID2 = "00000000-0000-4000-8000-000000000002"


class DurableReplayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "webhook-deliveries.sqlite"

    def tearDown(self):
        self.temp.cleanup()

    def store(self):
        return DurableReplayStore(self.path)

    def test_first_delivery_reserved(self):
        self.assertTrue(self.store().reserve_verified(ID, b"example"))

    def test_duplicate_rejected(self):
        store = self.store()
        self.assertTrue(store.reserve_verified(ID, b"example"))
        self.assertFalse(store.reserve_verified(ID, b"example"))

    def test_duplicate_altered_payload_rejected(self):
        self.assertTrue(self.store().reserve_verified(ID, b"example"))
        self.assertFalse(self.store().reserve_verified(ID, b"changed"))

    def test_restart_rejected(self):
        self.assertTrue(self.store().reserve_verified(ID, b"example"))
        self.assertFalse(DurableReplayStore(self.path).reserve_verified(ID, b"example"))

    def test_independent_deliveries(self):
        store = self.store()
        self.assertTrue(store.reserve_verified(ID, b"a"))
        self.assertTrue(store.reserve_verified(ID2, b"b"))

    def test_concurrent_only_one_wins(self):
        def work(_):
            return self.store().reserve_verified(ID, b"example")

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(work, range(8)))
        self.assertEqual(outcomes.count(True), 1)
        self.assertEqual(outcomes.count(False), 7)

    def test_invalid_identifier(self):
        with self.assertRaises(ValueError):
            self.store().reserve_verified("../escape", b"example")

    def test_invalid_payload(self):
        with self.assertRaises(ValueError):
            self.store().reserve_verified(ID, "wrong-type")

    def test_oversize_payload(self):
        with self.assertRaises(ValueError):
            self.store().reserve_verified(ID, b"x" * (1024 * 1024 + 1))

    def test_relative_path_denied(self):
        with self.assertRaises(ValueError):
            DurableReplayStore(Path("state.sqlite"))

    def test_missing_parent_fails_closed(self):
        store = DurableReplayStore(self.path.parent / "missing" / "state.sqlite")
        with self.assertRaises(ReplayStoreUnavailable):
            store.reserve_verified(ID, b"example")

    def test_corrupt_database_fails_closed(self):
        self.path.write_bytes(b"not a sqlite database")
        with self.assertRaises(ReplayStoreUnavailable):
            self.store().reserve_verified(ID, b"example")

    def test_not_a_trust_attestation(self):
        # Even a successfully stored delivery has no ability to validate HMAC
        # or authorize a GitHub App status; store holds only digest records.
        self.assertTrue(self.store().reserve_verified(ID, b"untrusted bytes"))
        with closing(sqlite3.connect(self.path)) as conn, conn:
            row = conn.execute("SELECT delivery_hash, payload_sha256 FROM deliveries").fetchone()
        self.assertEqual(len(row[0]), 64)
        self.assertEqual(len(row[1]), 64)
        self.assertNotIn(ID, row)


if __name__ == "__main__":
    unittest.main()
