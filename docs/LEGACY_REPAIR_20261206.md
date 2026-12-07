# Legacy representation-key repair lane - 2026-12-06

Status: safety guards and a read-only planner are implemented. There is no
rebuild executor or equivalence verifier. AION keeps research and shadow
authority only.

## Problem

A database written before the registration guard can contain two sources with
the same `(symbol, representation_id)`. A frame keys bars by that pair and can
carry only one series, so the later bar silently replaced the earlier one while
the atlas aggregated every event under the key. `verify` still reported the hash
chain as valid because it checked event rows, not source-key uniqueness.

A reconstructed pre-guard database with `vendor_a` and `vendor_b` both declaring
`NQ` / `clock:1m` reproduced the failure: `frame()` returned one bar and `verify`
succeeded. The refusal now reads:

```text
ValueError: legacy representation collision: (symbol='NQ', representation_id='clock:1m') is held by sources 'vendor_a', 'vendor_b'; refusing to build a frame because it would silently drop one series
```

The registration guard landed in `78b00fc` closes new databases. This lane
handles databases that predate it.

## What shipped

| Area | File | Change |
| --- | --- | --- |
| Collision audit | `aion/audit.py` | `representation_collisions_from_sources()` and `representation_collisions()` find keys held by more than one source; `audit_representation_keys()` reports key/collision counts and a `unique` flag; `require_unique_representation_keys()` raises the refusal above. |
| Frame guard | `aion/replay.py` | `frame()` calls the guard before the as-of read, scoped to `symbol` when one is supplied. Clean databases frame as before. |
| Chain verification | `aion/store.py` | `verify_chain()` runs the global collision audit after hash-chain and gap-history checks, so library callers and `aion verify` fail closed together. |
| CLI | `aion/cli.py` | `audit-representations` prints the audit. `repair-plan` does not construct `EventStore` (no schema initialization) and rejects a missing database through `argparse` with exit code 2. |
| Read-only planner | `aion/repair.py` | `plan_representation_repair()` reads through `mode=ro` plus `PRAGMA query_only=ON` and returns a deterministic plan and rebuild recipe. |
| Tests | `tests/test_legacy_representation_keys.py` | 11 tests covering the audit, frame refusal, library and CLI `verify` refusal, the installed-script E2E path, planner read-only behavior, determinism, missing-database handling and clean-database behavior. |

### Planner policy

- Within each collision, keep the source with the earliest first ledger
  position; ties break by `source_id`.
- Remap every other source to
  `@legacy-repair-<sha256(original + NUL + source_id)[:16]>`. The key is
  truncated to the 160-character limit and receives a `-N` suffix if it would
  collide.
- Target a new `<stem>.rebuilt<ext>` database. The source is never modified,
  and the recipe sets `source_is_read_only=true` and `overwrite_source=false`.
- Report source and event counts plus prediction and settlement counts. Warn
  when the target already exists and when predictions exist, because remapped
  representation IDs change frame hashes.

### Commits

| Commit | Purpose |
| --- | --- |
| `590270b` | Fail closed on legacy representation collisions (PR #13). |
| `8693dfa` | Enforce the collision audit in `EventStore.verify_chain()`. |
| `2ce37a3` | Cover the installed `aion verify` script against a legacy collision. |
| `a7471d6` | First read-only planner upload. |
| `be780c5` | Restore the complete `aion/store.py` after the truncated upload. |
| `563fada` | Add the planner module. |
| `43e6aa7` | Expose pure collision detection for read-only planners. |
| `34bfa83` | Add the `repair-plan` CLI command. |
| `fcf593c` | Cover read-only repair planning with tests. |

The large multi-file payload in `a7471d6` stored a truncated `aion/store.py`
(26,979 bytes, ending mid-`INSERT`). `be780c5` restored the complete file from
the prior blob without force-pushing or rewriting history. The final tree was
verified from a fresh clone.

## Verification

On a fresh clone of `fcf593c`:

```bash
python -m pytest -q
python -m unittest discover -s tests -q
```

Both forms passed 46 tests. The installed-CLI E2E test builds the pre-guard
database, runs the installed `aion` script, and asserts a non-zero exit plus
both source names and the "silently drop one series" explanation in stderr.

Planner evidence:

- Planning left the fixture database byte-identical
  (SHA-256 `dfb4e58d19af00c9ec87e354e4f4a87d2bb17ad5e76450661aa7705c39b7109d`).
- Repeated calls returned identical JSON.
- The fixture plan keeps `vendor_a` and remaps `vendor_b` to
  `clock:1m@legacy-repair-f9cd46d73a6e8764`.
- `repair-plan` on a missing database exited 2 and created no file.

Push CI at `fcf593c` reported overall `SUCCESS` with 7 successful checks and 2
skipped checks.

## Boundaries

- The planner does not execute the rebuild. An operator must create the target,
  replay events in ledger order, and run the verification commands in the
  recipe.
- No `repair-verify` exists to prove event-level equivalence, and frame hashes
  are not translated for remapped keys.
- The planner reads sources, event statistics, prediction counts and settlement
  counts through separate SELECTs without an explicit read transaction.
- The plan carries no database fingerprint or AION version, so it can go stale.
- Prediction and settlement impact is reported as counts only; affected IDs are
  not listed.
- `SCHEMA` has no `UNIQUE(symbol, representation_id)` constraint. The invariant
  is application-enforced.
- An existing default target only warns; the planner does not refuse it.
- The frame guard is symbol-scoped; `verify_chain()` and the audit are global.
- Prediction and settlement rows must not be copied into a rebuilt database
  blindly; remapping changes the frames they cite.
- No external or licensed database was migrated in this session.

The ranked follow-ups are recorded in `docs/REPAIR_BACKLOG.md`; the rule is
recorded in `docs/DECISIONS/ADR-0005.md`; the dated handoff is in
`docs/CURRENT_20261206.md`.
