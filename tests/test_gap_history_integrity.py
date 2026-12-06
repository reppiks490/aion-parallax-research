"""Gap history is evidence: a forged recovery row must be detectable.

`source_gap_history` drives `gaps_asof()` and therefore the book-quality status
of every as-of frame, but it is not covered by the event hash chain and
`verify_chain()` never reads it. Inserting one `recovered` row straight into
SQLite flips a historical frame from `sequence_gap` to `true_depth` while the
ledger still reports itself verified.
"""

import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from aion.contracts import EvidenceTier as Tier, Observation, SourceSpec
from aion.replay import frame
from aion.store import EventStore, GapError


class GapHistoryIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = EventStore(Path(self.temp.name) / "memory.sqlite3")
        self.store.register(SourceSpec(
            "depth", "book:l2", "NQ", ("book_snapshot", "book_delta"), Tier.TRUE_DEPTH,
            hashlib.sha256(b"depth").hexdigest(), sequence_policy="contiguous",
            origin="unit_test", license_reference="unit-test", evidence_reference="unit-test",
        ))

    def event(self, name, *, sequence, kind="book_delta", event_ns=12, available_ns=13, payload=None):
        return Observation("depth", name, 1, kind, event_ns, available_ns, available_ns,
                           Tier.TRUE_DEPTH,
                           payload or {"side": "bid", "price": 99, "size": 8, "action": "set"},
                           sequence=sequence)

    def make_gap(self):
        self.store.append(Observation(
            "depth", "s1", 1, "book_snapshot", 10, 11, 11, Tier.TRUE_DEPTH,
            {"bids": [[99, 5]], "asks": [[100, 4]]}, sequence=1,
        ))
        with self.assertRaises(GapError):
            self.store.append(self.event("d3", sequence=3))
        self.assertEqual(frame(self.store, 13)["books"]["depth"]["status"], "sequence_gap")

    def test_forged_recovery_row_flips_a_frame_and_verify_chain_misses_it(self):
        self.make_gap()
        self.assertTrue(self.store.verify_chain()["verified"])

        # No append path, no recovery event, no hash-chain entry: one raw row.
        with closing(sqlite3.connect(self.store.path)) as db:
            db.execute(
                "INSERT INTO source_gap_history(source_id,available_ns,state,previous_sequence,observed_sequence)"
                " VALUES (?,?,?,?,?)",
                ("depth", 13, "recovered", 1, 3),
            )
            db.commit()

        self.assertEqual(frame(self.store, 13)["books"]["depth"]["status"], "true_depth")
        with self.assertRaisesRegex(ValueError, "gap history"):
            self.store.verify_chain()

    def test_genuine_recovery_still_verifies(self):
        self.make_gap()
        recovery = Observation(
            "depth", "s5", 1, "book_snapshot", 14, 15, 15, Tier.TRUE_DEPTH,
            {"bids": [[99, 7]], "asks": [[100, 4]]}, sequence=5,
            quality_flags=("provider_recovery",),
        )
        self.store.append(recovery)
        self.assertEqual(self.store.gaps(), [])
        report = self.store.verify_chain()
        self.assertTrue(report["verified"])
        self.assertEqual(report["gap_transitions_verified"], 2)

    def test_gap_row_must_match_an_existing_sequence(self):
        self.make_gap()
        with closing(sqlite3.connect(self.store.path)) as db:
            db.execute(
                "INSERT INTO source_gap_history(source_id,available_ns,state,previous_sequence,observed_sequence)"
                " VALUES (?,?,?,?,?)",
                ("depth", 14, "gap", 999, 1000),
            )
            db.commit()
        with self.assertRaisesRegex(ValueError, "gap history"):
            self.store.verify_chain()


if __name__ == "__main__":
    unittest.main()
