"""A settlement cannot record an outcome that has not happened yet.

`settle()` checks only that `outcome_ns >= horizon_ns`. Nothing compares it with
the clock the ledger actually records at, so a caller can write a "resolved"
outcome dated hours or years ahead. Backdated settlements (the normal replay and
backfill path) must keep working, and the small forward tolerance the store
already implies for clock skew must be an explicit, named bound.
"""

import hashlib
import tempfile
import time
import unittest
from pathlib import Path

from aion.contracts import EvidenceTier as Tier, Observation, SourceSpec
from aion.replay import frame
from aion.store import EventStore

SECOND = 1_000_000_000


class SettlementClockTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = EventStore(Path(self.temp.name) / "memory.sqlite3")
        self.store.register(SourceSpec(
            "bar", "clock:1m", "NQ", ("bar",), Tier.CANDLE_PROXY,
            hashlib.sha256(b"bar").hexdigest(),
            origin="unit_test", license_reference="unit-test", evidence_reference="unit-test",
        ))

    def prediction(self):
        event = self.store.append(Observation(
            "bar", "row", 1, "bar", 10, 11, 11, Tier.CANDLE_PROXY,
            {"open": 1, "high": 2, "low": 1, "close": 2},
        ))
        return self.store.predict(
            decision_ns=20, horizon_ns=30, model_id="m1", symbol="NQ",
            forecast=0.7, confidence=0.8, abstain=False, reason_codes=["test"],
            evidence_hashes=[event["event_hash"]],
            frame_hash=frame(self.store, 20)["frame_hash"],
        )

    def test_future_outcome_is_rejected(self):
        prediction_id = self.prediction()["prediction_id"]
        future = time.time_ns() + 3600 * SECOND
        with self.assertRaisesRegex(ValueError, "settlement"):
            self.store.settle(prediction_id, outcome_ns=future,
                              realized_move=1.0, outcome_reference="not-yet-observed")
        self.assertIsNone(self.store.predictions()[0]["settlement"])

    def test_backdated_settlement_still_succeeds(self):
        prediction_id = self.prediction()["prediction_id"]
        settlement = self.store.settle(prediction_id, outcome_ns=31,
                                       realized_move=-2.0, outcome_reference="historic-fixture")
        self.assertEqual(settlement["outcome_ns"], 31)
        self.assertFalse(settlement["outcome_verified"])
        self.assertEqual(self.store.predictions()[0]["settlement"]["realized_move"], -2.0)

    def test_named_skew_bound_is_explicit_and_small(self):
        from aion.store import SETTLEMENT_CLOCK_SKEW_NS

        self.assertIsInstance(SETTLEMENT_CLOCK_SKEW_NS, int)
        self.assertGreater(SETTLEMENT_CLOCK_SKEW_NS, 0)
        self.assertLessEqual(SETTLEMENT_CLOCK_SKEW_NS, 60 * SECOND)
        prediction_id = self.prediction()["prediction_id"]
        # Inside the documented tolerance: accepted.
        self.store.settle(prediction_id, outcome_ns=time.time_ns() + SETTLEMENT_CLOCK_SKEW_NS // 2,
                          realized_move=1.0, outcome_reference="clock-skew")
        self.assertIsNotNone(self.store.predictions()[0]["settlement"])

    def test_just_beyond_the_skew_bound_is_rejected(self):
        from aion.store import SETTLEMENT_CLOCK_SKEW_NS

        prediction_id = self.prediction()["prediction_id"]
        too_far = time.time_ns() + SETTLEMENT_CLOCK_SKEW_NS + 5 * SECOND
        with self.assertRaisesRegex(ValueError, "settlement"):
            self.store.settle(prediction_id, outcome_ns=too_far,
                              realized_move=1.0, outcome_reference="beyond-skew")


if __name__ == "__main__":
    unittest.main()
