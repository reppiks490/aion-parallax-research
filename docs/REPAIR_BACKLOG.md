# Legacy repair follow-up backlog

Status: ranked follow-ups recorded 2026-12-07 from the 2026-12-06 legacy
representation-key repair lane; item 5 completed on 2026-12-09. Other remaining
items are unchanged by that repair. Ranks express expected safety value, not a
schedule. Nothing here authorizes an in-place rewrite of a ledger.

## Ranked follow-ups

### Safe repair path

1. **Gated `aion repair-apply` executor.** Execute a reviewed plan into a new
   target database with an explicit target argument, a refusal to overwrite,
   and an operator confirmation gate. Keep the source read-only. Reuse the
   recipe's ordering and key mapping rather than re-deriving them.
2. **`aion repair-verify` equivalence checker.** Compare the source and rebuilt
   databases event by event: source identity and manifest hash, ledger position,
   event clocks, sequence, plane, evidence tier, payload, quality flags and gap
   transitions. Allow only the planned representation-key changes, and report a
   key-translation table plus frame-hash deltas.
3. **Plan-to-database fingerprint and staleness binding.** Record a schema
   version, AION version, database identity and a stable digest of the source
   state in the plan, then make any future apply step refuse a database that no
   longer matches.
4. **Exact prediction and settlement blast radius.** Replace the current counts
   with the affected prediction IDs and settlement rows, whether each frozen
   frame changes under the remap, and whether the row can be retained, re-issued
   or must be treated as archive-only. Do not copy rows blindly.
5. **Consistent-snapshot planning reads — completed 2026-12-09.** Sources,
   event statistics, predictions and settlements are read inside one explicit
   read transaction. A deterministic concurrent-writer regression proves that
   planning cannot mix pre-write prediction counts with post-write settlement
   counts. Failed reads release the snapshot and leave source bytes unchanged.
   See `docs/CURRENT.md` for the exact base and verification. This does not bind
   a plan to future database state; fingerprint/staleness work remains item 3.

### Plan completeness and storage invariant

6. **Machine-readable table manifest and expected gap transitions.** Emit
   per-table counts and ranges, plus the gap transitions a rebuild must
   reproduce and their expected state changes. This gives a verifier a concrete
   target instead of aggregate counts.
7. **Storage-level uniqueness in `SCHEMA`.** Add a unique constraint or index on
   `(symbol, representation_id)` so SQLite enforces the invariant. A migration
   must fail closed on existing collisions and depend on the repair path rather
   than skipping the check.
8. **Refuse an existing target.** Turn the current warning into a hard error so
   a rebuild can never write into a pre-existing default target.
9. **`repair-plan --fail-on-collisions` exit code.** Give automation a
   non-zero result when collisions exist, while keeping the default informational
   output and exit 0.
10. **Plan schema contract.** Publish a versioned JSON Schema under `contracts/`
    for the plan and recipe so downstream automation can validate it before
    acting.
11. **Schema and version preflight.** Check required tables, columns and
    `user_version` before planning. Return a clear refusal for an unknown or
    newer schema instead of partially reading it.
12. **Per-source event digest manifest.** Include each source's event hashes or
    a per-source digest so a rebuilt database can be compared without copying
    the source file.

### Coverage and operations

13. **Golden legacy-database E2E.** Generate a pre-guard fixture in CI, then run
    plan, apply and verify against it. Keep the fixture generated from code
    rather than checking in a binary database.
14. **Property tests for key remapping.** Cover determinism, the 160-character
    limit, collision-freedom against existing keys, and idempotence across
    repeated plans.
15. **Gap-transition replay test.** Prove a rebuild preserves expected gap
    transitions, including the current `append()` behavior that commits a gap
    transition and then raises `GapError`.
16. **Operator runbook.** Document triage, plan review, target selection, replay,
    `verify` plus `audit-representations`, retention of the source, and what to
    do when verification fails.
17. **Documentation pass (completed).** `ADR-0005`, the 2026-12-06 session
    summary, this backlog, the dated `CURRENT_20261206.md` checkpoint and the
    README command list now record the lane. The operator runbook remains item
    16.

If the lane must stay permanently read-only, remaining items 2 and 4 come first;
item 5 is complete. Items 1, 3 and 6 assume an eventual rebuild.

## Deliberately not proposed

- Updating the original database in place, deleting a colliding source, or
  merging the two series.
- Making `frame`, `verify` or `audit` auto-repair or silently choose a winner.
- Copying prediction or settlement rows into a rebuilt database without
  re-issuing them against rebuilt frames.
- Adding a storage uniqueness constraint as a bare migration on existing
  collisions without a repair path.
- Treating remapped representation IDs as equivalent to the originals for frame
  identity or hash comparison.
