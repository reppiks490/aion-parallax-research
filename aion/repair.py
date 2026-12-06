"""Read-only plans for rebuilding a ledger with legacy duplicate source keys."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import shlex

from .audit import representation_collisions
from .store import EventStore


_MAX_NAME = 160
_MAX_NS = (1 << 63) - 1


def _event_stats(store: EventStore) -> dict[str, dict]:
    """Summarise every source's events without changing the ledger."""
    stats: dict[str, dict] = {}
    for item in store.asof(_MAX_NS, include_revisions=True):
        source_id = item["source"]
        event = item["event"]
        row = stats.setdefault(source_id, {
            "event_count": 0,
            "first_position": item["position"],
            "last_position": item["position"],
            "first_available_ns": event["available_ns"],
            "last_available_ns": event["available_ns"],
        })
        row["event_count"] += 1
        row["first_position"] = min(row["first_position"], item["position"])
        row["last_position"] = max(row["last_position"], item["position"])
        row["first_available_ns"] = min(row["first_available_ns"], event["available_ns"])
        row["last_available_ns"] = max(row["last_available_ns"], event["available_ns"])
    return stats


def _keep_source(source_ids: list[str], stats: dict[str, dict]) -> str:
    """Keep the oldest series under the original key; ties are deterministic."""
    return min(
        source_ids,
        key=lambda source_id: (
            stats.get(source_id, {}).get("first_position", _MAX_NS),
            source_id,
        ),
    )


def _new_representation_id(symbol: str, original: str, source_id: str,
                          used: set[tuple[str, str]]) -> str:
    """Return a deterministic, valid, collision-free replacement key."""
    digest = sha256(f"{original}\0{source_id}".encode("utf-8")).hexdigest()[:16]
    counter = 1
    while True:
        suffix = f"@legacy-repair-{digest}" + (f"-{counter}" if counter > 1 else "")
        candidate = original[:max(1, _MAX_NAME - len(suffix))] + suffix
        if (symbol, candidate) not in used:
            used.add((symbol, candidate))
            return candidate
        counter += 1


def _target_path(path: Path) -> Path:
    return path.with_name(f"{path.stem}.rebuilt{path.suffix or '.sqlite3'}")


def plan_representation_repair(store: EventStore) -> dict:
    """Describe a safe rebuild without writing to the source database.

    The original ledger is never modified. One source per collision keeps the
    original representation key; every other source receives a deterministic
    ``@legacy-repair-*`` key so both series survive in the rebuilt database.
    """
    collisions = representation_collisions(store)
    sources = {source["source_id"]: source for source in store.sources()}
    stats = _event_stats(store)
    used = {(source["symbol"], source["representation_id"])
            for source in sources.values()}

    actions: dict[str, str] = {}
    keep_by_key: dict[tuple[str, str], str] = {}
    remap_by_key: dict[tuple[str, str], list[str]] = {}
    for collision in collisions:
        key = (collision["symbol"], collision["representation_id"])
        keep = _keep_source(collision["source_ids"], stats)
        keep_by_key[key] = keep
        remap: list[str] = []
        for source_id in collision["source_ids"]:
            if source_id == keep:
                actions[source_id] = "keep"
            else:
                actions[source_id] = "remap"
                remap.append(source_id)
        remap_by_key[key] = remap

    mapping: list[dict] = []
    mapping_by_id: dict[str, dict] = {}
    for source_id in sorted(sources):
        source = sources[source_id]
        action = actions.get(source_id, "keep")
        new_representation_id = source["representation_id"]
        if action == "remap":
            new_representation_id = _new_representation_id(
                source["symbol"], source["representation_id"], source_id, used
            )
        stat = stats.get(source_id, {})
        row = {
            "source_id": source_id,
            "action": action,
            "original_representation_id": source["representation_id"],
            "new_representation_id": new_representation_id,
            "event_count": stat.get("event_count", 0),
            "first_position": stat.get("first_position"),
            "last_position": stat.get("last_position"),
            "first_available_ns": stat.get("first_available_ns"),
            "last_available_ns": stat.get("last_available_ns"),
            "source_spec": {**source, "representation_id": new_representation_id},
        }
        mapping.append(row)
        mapping_by_id[source_id] = row

    planned_collisions = []
    for collision in collisions:
        key = (collision["symbol"], collision["representation_id"])
        planned_collisions.append({
            "symbol": collision["symbol"],
            "representation_id": collision["representation_id"],
            "source_ids": collision["source_ids"],
            "keep_source_id": keep_by_key[key],
            "remap_source_ids": remap_by_key[key],
            "sources": [
                {
                    "source_id": source_id,
                    "action": mapping_by_id[source_id]["action"],
                    "event_count": mapping_by_id[source_id]["event_count"],
                    "first_position": mapping_by_id[source_id]["first_position"],
                    "last_position": mapping_by_id[source_id]["last_position"],
                }
                for source_id in collision["source_ids"]
            ],
        })

    predictions = store.predictions()
    settlement_count = sum(1 for row in predictions if row["settlement"] is not None)
    impact = {
        "source_count": len(sources),
        "event_count": sum(row["event_count"] for row in mapping),
        "prediction_count": len(predictions),
        "settlement_count": settlement_count,
    }

    recipe = None
    if planned_collisions:
        target = _target_path(store.path)
        warnings: list[str] = []
        if target.exists():
            warnings.append(
                "target database already exists; choose a new target before rebuilding"
            )
        if predictions:
            warnings.append(
                "rebuilding with remapped representation IDs changes frame hashes; "
                "retain the original database for prediction and settlement records, "
                "and do not copy those rows unless they are re-issued against rebuilt frames"
            )
        quoted_target = shlex.quote(str(target))
        recipe = {
            "source_database": str(store.path),
            "target_database": str(target),
            "source_is_read_only": True,
            "overwrite_source": False,
            "selection_basis": (
                "within each collision, keep the source with the earliest first "
                "ledger position; break ties by source_id"
            ),
            "source_mapping": mapping,
            "steps": [
                f"Keep {store.path} untouched and read-only; it is the archive of record.",
                f"Create {target} as a new database; it must not already exist.",
                "Register every source in source_mapping; keep source_id, symbol, "
                "capabilities, source_sha256, evidence tier, sequence policy and "
                "provenance unchanged, using new_representation_id as the key.",
                "Replay every event from the original database in original ledger "
                "position order under its original source_id; preserve source_event_id, "
                "revision, event/available/ingestion clocks, sequence, plane, evidence "
                "tier, payload and quality flags.",
                "Preserve sequence-gap semantics during replay; resolve a gap only "
                "with the original authenticated recovery snapshot.",
                f"Run `aion --db {quoted_target} verify` and "
                f"`aion --db {quoted_target} audit-representations`; verify must report "
                "verified true and audit-representations must report unique true.",
            ],
            "verification_commands": [
                f"aion --db {quoted_target} verify",
                f"aion --db {quoted_target} audit-representations",
            ],
            "warnings": warnings,
        }

    return {
        "schema": 1,
        "read_only": True,
        "database": str(store.path),
        "requires_rebuild": bool(planned_collisions),
        "collision_count": len(planned_collisions),
        "collisions": planned_collisions,
        "impact": impact,
        "recipe": recipe,
    }
