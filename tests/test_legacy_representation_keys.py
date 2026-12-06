import hashlib
import io
import json
import sqlite3
import subprocess
import sysconfig
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from aion.audit import audit_representation_keys, representation_collisions
from aion.cli import main
from aion.contracts import EvidenceTier as Tier, Observation, SourceSpec, canonical, digest
from aion.repair import plan_representation_repair
from aion.replay import frame
from aion.store import EventStore


def spec(source_id: str) -> SourceSpec:
    return SourceSpec(
        source_id,
        "clock:1m",
        "NQ",
        ("bar",),
        Tier.CANDLE_PROXY,
        hashlib.sha256(source_id.encode()).hexdigest(),
        origin="synthetic",
        license_reference="unit-test",
        evidence_reference="unit-test",
    )


def bar(source_id: str, price: float) -> Observation:
    return Observation(
        source_id,
        "b1",
        1,
        "bar",
        100,
        100,
        100,
        Tier.CANDLE_PROXY,
        {"open": price, "high": price, "low": price, "close": price, "volume": 1},
        availability_basis="synthetic",
        quality_flags=("synthetic",),
    )


class LegacyRepresentationKeyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = EventStore(Path(self.temp.name) / "legacy.sqlite3")
        self.store.register(spec("vendor_a"))
        self.store.append(bar("vendor_a", 1.0))

        # Simulate a database written before the registration guard existed:
        # sources only rejects UPDATE/DELETE, so a legacy row can be inserted.
        vendor_b = spec("vendor_b")
        with sqlite3.connect(self.store.path) as con:
            con.execute(
                "INSERT INTO sources VALUES (?,?,?)",
                (vendor_b.source_id, canonical(vendor_b.to_dict()), digest(vendor_b.to_dict())),
            )
        self.store.append(bar("vendor_b", 2.0))

    def test_audit_reports_both_sources_for_a_legacy_key(self):
        self.assertEqual(
            representation_collisions(self.store),
            [{"symbol": "NQ", "representation_id": "clock:1m",
              "source_ids": ["vendor_a", "vendor_b"]}],
        )
        report = audit_representation_keys(self.store)
        self.assertEqual(report["representation_keys"], 1)
        self.assertFalse(report["unique"])
        self.assertEqual(len(report["collisions"]), 1)

    def test_frame_refuses_instead_of_silently_dropping_one_series(self):
        with self.assertRaisesRegex(
            ValueError,
            r"legacy representation collision: \(symbol='NQ', "
            r"representation_id='clock:1m'\).*'vendor_a'.*'vendor_b'.*"
            r"silently drop one series",
        ):
            frame(self.store, 10_000)

    def test_verify_chain_refuses_a_legacy_collision_for_library_callers(self):
        with self.assertRaisesRegex(
            ValueError,
            r"legacy representation collision: \(symbol='NQ', "
            r"representation_id='clock:1m'\).*'vendor_a'.*'vendor_b'.*",
        ):
            self.store.verify_chain()

    def test_verify_command_refuses_a_legacy_collision(self):
        with self.assertRaisesRegex(ValueError, "legacy representation collision"):
            main(["--db", str(self.store.path), "verify"])

    def test_installed_verify_command_refuses_a_legacy_collision(self):
        installed = Path(sysconfig.get_path("scripts")) / "aion"
        self.assertTrue(installed.is_file(), f"installed aion script not found at {installed}")

        completed = subprocess.run(
            [str(installed), "--db", str(self.store.path), "verify"],
            cwd=self.temp.name,
            capture_output=True,
            text=True,
        )

        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("legacy representation collision", completed.stderr)
        self.assertIn("(symbol='NQ', representation_id='clock:1m')", completed.stderr)
        self.assertIn("'vendor_a'", completed.stderr)
        self.assertIn("'vendor_b'", completed.stderr)
        self.assertIn("refusing to build a frame because it would silently drop one series",
                      completed.stderr)

    def test_repair_plan_is_read_only_and_names_both_sources(self):
        before = self.store.path.read_bytes()
        plan = plan_representation_repair(self.store.path)

        self.assertTrue(plan["read_only"])
        self.assertTrue(plan["requires_rebuild"])
        self.assertEqual(plan["collision_count"], 1)
        collision = plan["collisions"][0]
        self.assertEqual(collision["source_ids"], ["vendor_a", "vendor_b"])
        self.assertEqual(collision["keep_source_id"], "vendor_a")
        self.assertEqual(collision["remap_source_ids"], ["vendor_b"])
        self.assertEqual(plan["impact"]["event_count"], 2)

        mapping = {row["source_id"]: row for row in plan["recipe"]["source_mapping"]}
        self.assertEqual(mapping["vendor_a"]["action"], "keep")
        self.assertEqual(mapping["vendor_b"]["action"], "remap")
        self.assertNotEqual(
            mapping["vendor_b"]["new_representation_id"], "clock:1m"
        )
        self.assertEqual(
            mapping["vendor_b"]["source_spec"]["representation_id"],
            mapping["vendor_b"]["new_representation_id"],
        )
        self.assertTrue(plan["recipe"]["source_is_read_only"])
        self.assertFalse(plan["recipe"]["overwrite_source"])
        self.assertNotEqual(plan["recipe"]["target_database"], plan["database"])
        self.assertIn("untouched", plan["recipe"]["steps"][0])

        self.assertEqual(before, self.store.path.read_bytes())
        self.assertEqual(plan, plan_representation_repair(self.store.path))

    def test_repair_plan_is_empty_on_a_clean_database(self):
        clean = EventStore(Path(self.temp.name) / "clean-plan.sqlite3")
        clean.register(spec("vendor_a"))
        clean.append(bar("vendor_a", 1.0))

        plan = plan_representation_repair(clean.path)

        self.assertTrue(plan["read_only"])
        self.assertFalse(plan["requires_rebuild"])
        self.assertEqual(plan["collision_count"], 0)
        self.assertEqual(plan["collisions"], [])
        self.assertIsNone(plan["recipe"])
        self.assertEqual(plan["impact"]["source_count"], 1)
        self.assertEqual(plan["impact"]["event_count"], 1)

    def test_repair_plan_command_prints_the_plan(self):
        before = self.store.path.read_bytes()
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main(["--db", str(self.store.path), "repair-plan"]), 0)

        output = json.loads(stdout.getvalue())
        self.assertTrue(output["read_only"])
        self.assertTrue(output["requires_rebuild"])
        self.assertEqual(output["collisions"][0]["source_ids"],
                         ["vendor_a", "vendor_b"])
        self.assertEqual(before, self.store.path.read_bytes())

    def test_repair_plan_does_not_create_a_missing_database(self):
        missing = Path(self.temp.name) / "missing.sqlite3"
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["--db", str(missing), "repair-plan"])
        self.assertFalse(missing.exists())

    def test_verify_command_succeeds_on_a_clean_database(self):
        clean = EventStore(Path(self.temp.name) / "clean-cli.sqlite3")
        clean.register(spec("vendor_a"))
        clean.append(bar("vendor_a", 1.0))

        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main(["--db", str(clean.path), "verify"]), 0)

        output = json.loads(stdout.getvalue())
        self.assertEqual(output["events"], 1)
        self.assertEqual(output["gap_transitions_verified"], 0)
        self.assertTrue(output["verified"])

    def test_unique_database_still_frames_and_audits_clean(self):
        clean = EventStore(Path(self.temp.name) / "clean.sqlite3")
        clean.register(spec("vendor_a"))
        clean.append(bar("vendor_a", 1.0))
        self.assertTrue(audit_representation_keys(clean)["unique"])
        result = frame(clean, 10_000)
        self.assertEqual([(p["source_id"], p["close"]) for p in result["prices"]],
                         [("vendor_a", 1.0)])
