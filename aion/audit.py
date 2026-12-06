"""Read-only audits for data created before the registration guard existed."""
from __future__ import annotations

from collections import defaultdict

from .store import EventStore


def representation_collisions_from_sources(sources: list[dict]) -> list[dict]:
    """Return every (symbol, representation_id) held by more than one source."""
    grouped: dict[tuple[str, str], list[str]] = defaultdict(list)
    for source in sources:
        grouped[(source["symbol"], source["representation_id"])].append(source["source_id"])
    return [
        {
            "symbol": symbol,
            "representation_id": representation_id,
            "source_ids": sorted(source_ids),
        }
        for (symbol, representation_id), source_ids in sorted(grouped.items())
        if len(source_ids) > 1
    ]


def representation_collisions(store: EventStore) -> list[dict]:
    """Return every colliding source key in a store."""
    return representation_collisions_from_sources(store.sources())


def audit_representation_keys(store: EventStore) -> dict:
    """Summarise whether the database has one source per representation key."""
    collisions = representation_collisions(store)
    keys = {(source["symbol"], source["representation_id"]) for source in store.sources()}
    return {
        "representation_keys": len(keys),
        "collisions": collisions,
        "unique": not collisions,
    }


def require_unique_representation_keys(store: EventStore, *, symbol: str | None = None) -> None:
    """Fail closed instead of letting a frame silently choose one legacy series."""
    relevant = [
        collision for collision in representation_collisions(store)
        if symbol is None or collision["symbol"] == symbol
    ]
    if not relevant:
        return
    first = relevant[0]
    sources = ", ".join(repr(source_id) for source_id in first["source_ids"])
    raise ValueError(
        f"legacy representation collision: (symbol={first['symbol']!r}, "
        f"representation_id={first['representation_id']!r}) is held by sources {sources}; "
        "refusing to build a frame because it would silently drop one series"
    )
