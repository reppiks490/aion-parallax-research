import hashlib
import tempfile
import unittest
from pathlib import Path

from aion.contracts import EvidenceTier as Tier, Observation, SourceSpec
from aion.replay import frame
from aion.store import EventStore


def spec(source_id, *, representation="clock:1m", symbol="NQ"):
    return SourceSpec(source_id, representation, symbol, ("bar",), Tier.CANDLE_PROXY,
                      hashlib.sha256(source_id.encode()).hexdigest(), origin="synthetic",
                      license_reference="unit-test", evidence_reference="unit-test")


def bar(source_id, px):
    return Observation(source_id=source_id, source_event_id="bar-1", revision=1, kind="bar",
                       event_ns=100, available_ns=100, ingested_ns=100,
                       evidence_tier=Tier.CANDLE_PROXY,
                       payload={"open": px, "high": px, "low": px, "close": px, "volume": 1},
                       availability_basis="synthetic", quality_flags=("synthetic",))


class RepresentationCollisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = EventStore(Path(self.tmp.name) / "collision.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def test_second_source_with_same_key_is_rejected_and_names_both(self):
        self.store.register(spec("vendor_a"))
        with self.assertRaises(ValueError) as caught:
            self.store.register(spec("vendor_b"))
        message = str(caught.exception)
        for piece in ("vendor_a", "vendor_b", "NQ", "clock:1m"):
            self.assertIn(piece, message)
        self.assertEqual([s["source_id"] for s in self.store.sources()], ["vendor_a"])

    def test_idempotent_reregistration_of_the_same_source_is_allowed(self):
        self.store.register(spec("vendor_a"))
        self.store.register(spec("vendor_a"))
        self.assertEqual(len(self.store.sources()), 1)

    def test_other_symbol_or_representation_is_not_a_collision(self):
        self.store.register(spec("vendor_a"))
        self.store.register(spec("vendor_b", symbol="ES"))
        self.store.register(spec("vendor_c", representation="clock:5m"))
        self.assertEqual(len(self.store.sources()), 3)

    def test_rejected_source_never_appears_in_frame_counts(self):
        self.store.register(spec("vendor_a"))
        with self.assertRaises(ValueError):
            self.store.register(spec("vendor_b"))
        self.store.append(bar("vendor_a", 1.0))
        result = frame(self.store, 10_000)
        self.assertEqual(result["source_count"], 1)
        self.assertEqual(len(result["evidence_hashes"]), 1)
        self.assertEqual([p["source_id"] for p in result["prices"]], ["vendor_a"])


if __name__ == "__main__":
    unittest.main()
