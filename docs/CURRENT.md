# Current state — 2026-12-09

## Consistent read-only repair planning

Base: `main` at `341388e8efa6902a5416f46d5f52724ba964f65f`. Branch:
`chatgpt/consistent-repair-snapshot-20261209`. This closes repair backlog
item 5 without adding a rebuild executor or changing the plan schema.

The planner now reads sources, event statistics, prediction counts and
settlement counts inside one explicit read transaction on its existing
`mode=ro`, `query_only=ON` connection. It rolls back the read transaction and
closes the connection on success or failure.

A deterministic synthetic WAL fixture reproduced a torn plan: an independent
writer committed a prediction and its settlement between the planner's count
queries, and the planner reported zero predictions but one settlement. That
combination never existed as a committed database state. The repaired planner
retains the original zero/zero snapshot while the writer completes; a later
plan sees one/one. A malformed-source regression also confirms that failed
planning leaves source bytes unchanged and releases the read lock.

Changed files:
- `aion/repair.py` — one transaction around every planning read; guaranteed cleanup.
- `tests/test_legacy_representation_keys.py` — concurrent-writer and failed-read regressions.
- `docs/CURRENT.md` — this checkpoint.
- `docs/REPAIR_BACKLOG.md` — item 5 marked complete; other work remains open.

Verification on Python 3.12.16, with an isolated editable installation:

```bash
python -m pip install --no-index --no-deps --no-build-isolation -e .
python -m unittest discover -s tests -v
python -m compileall -q aion tests
git diff --check
```

The complete unittest suite passed **48 tests**. Before the source repair, the
new concurrency test failed with the zero/one mismatch; the failed-read cleanup
control passed. All four JSON contracts parsed, and `node --check` passed for
the cockpit's inline script. Installed `aion` commands `demo`, `verify` and
`repair-plan` passed on a temporary synthetic database: 22 events verified,
five sources, one prediction and one settlement. Repeated plans were identical
and planning left the database bytes unchanged.

The selection/remap policy, schema, scientific rules and research-only authority
are unchanged. A consistent read snapshot is not a staleness fingerprint:
writers may advance the ledger after the snapshot. Rebuild execution,
equivalence verification, plan binding and exact prediction/settlement blast
radius remain unresolved. No external database was migrated, and hosted checks
remain a publication-time gate. Earlier dated checkpoints are preserved below.

## Earlier state — 2026-09-23

## 2026-10-05 workflow assurance evolution

GitHub Actions assurance is expanded on branch `chatgpt/workflow-evolution-20261005` without changing
AION's research-only authority or any evidence/scientific contract.

Changed file:
- `.github/workflows/parallax-tests.yml`

Automated gates now cover:
- Python 3.11/3.12/3.13 compilation and the complete unittest suite;
- JSON contract parsing;
- inline cockpit JavaScript syntax under Node 22;
- an isolated synthetic demo/replay/verify smoke path;
- daily scheduled drift detection plus push, pull-request and manual execution;
- least-privilege read permissions, concurrency cancellation, bounded timeouts,
  and failure-only synthetic diagnostics.

Expected verification commands represented by CI:
- `python -m compileall -q aion tests`
- `python -m unittest discover -s tests -v`
- JSON parsing for every `contracts/*.json`
- `node --check` for each inline cockpit script
- `python -m aion.cli --db .ci-aion/replay.sqlite3 demo`
- `python -m aion.cli --db .ci-aion/replay.sqlite3 verify`

Unresolved boundary: this workflow deliberately does not authenticate market
data, spend protected holdouts, connect a broker, or convert synthetic replay
into performance evidence. Those remain explicit integration/review gates.


## CA continuation checkpoint

The source-only handoff ZIP in `Icarus` commit `20c1f15` was verified at
SHA-256 `32ca851227bbce99d58df1e39fb69ac08f9fc2f42ba5a05239018f624dc1ce40`,
extracted without path traversal, and imported into the private native repo
`reppiks490/aion-parallax-research` at import commit `ca9f575`. The original
Work task's Git history was not present in the ZIP, so this is a new import
history, not a claim to have recovered earlier commits. Its 11 baseline tests
passed locally. `aion/parallax_manifest.py` adds a research-only ZIP-native
inventory (ADR-0003); it has no data-feed, sibling or order adapter. Source
identity and availability remain unverified. An independent review is pending.

The first PARALLAX archive inventory now reconciles the physical corpus:
659 ZIP CSV members and 803 extracted files have the same 542 byte-distinct
contents. See `docs/CORPUS_RECONCILIATION_20260923.md` for exact counts,
method, and remaining identity/clock blockers. Unit tests now pass 13/13.

The baseline demo's historical 21-event/head-hash claim below predates the
15-second depth freshness gate. The continuation adds one explicitly synthetic
book update so the demo has 22 events and does not portray a stale book as
current. Do not reuse the old head hash as the current demo receipt.

AION prediction contract v2 now records local issuance time and event/gap
ledger cutoffs. A frozen frame can be reconstructed after a late historical
import; retrospective replay and unverified outcomes are explicitly ineligible
for performance claims. This does not authenticate a provider clock or an
outcome source. The independent review remains open on those boundaries.

Verification after the CA repairs: Python 3.11 `unittest discover -s tests -q`
passes 21/21; a fresh synthetic demo verifies 22 events with head
`c0489a8d48f48ca1288c54339b3060bb9d57bf021cf238c77518004ca7eeb1ff`;
all four JSON schemas parse and cockpit JavaScript parses under Node. The
independent review findings and unresolved gates are in
`docs/CA_REVIEW_20260923.md`.

## Goal

Build AION as the shared decision-time market memory and an explorable time-machine cockpit for the Icarus stack. The owner explicitly requested the more compelling, interactive version and authorized implementation.

## New owner request — proposed next layer

The remainder of this document was imported from the original source ZIP.
Its old publication status and 11-test count are historical; the CA
continuation checkpoint above is the current state.

The owner requested one exceptionally interesting hybrid build using primarily the expected ~800 CSVs and asked for GitHub access so every agent can share the work. `docs/PARALLAX-PROPOSAL.md` is the proposed AION extension, **not an implementation**. On 2026-09-23, GitHub browser access as `reppiks490` revealed a second public archive: `csv-data-multi-chart-type` at `a482e7d1801fa7fa5aec093960097c0051c0403c` has 33 usable CSV members in one ZIP, 29 byte-distinct from the earlier nine ZIPs. Together with `multi-level-csv` at `ce82124352762c14eb33836a5c894bc3a2a71dfe`, the accessible checkpoint has **659 usable archive entries across ten ZIPs, 542 byte-distinct contents and roughly 13,787,630 data rows**. Reconcile the expected ~800 before claiming complete coverage. Browser sign-in was confirmed; remote write has not yet been verified.

## Completed in this local repository

- Source and observation contracts, source capability/evidence-tier firewall.
- Append-only hash-linked SQLite event ledger, revisions, as-of queries, gap recovery and tamper detection.
- Immutable evidence-bound forecasts and later outcome settlement.
- Deterministic price/flow/book/macro replay, causal pivot confirmation, separated chart representations and descriptive cross-asset terrain.
- Labeled volatility, depth, macro and source-loss scenarios.
- Loopback, read-only time-machine cockpit, evidence detail, four-system preview packets and a fully synthetic demo.
- JSON Schemas for source, observation and prediction exchange fields in `contracts/`.
- Standard-library `unittest` suite covering timing, identity, immutability, gap recovery, source labels, scenario labels and HTTP outcome hiding.

## Verification

On 2026-09-23: `python -m unittest discover -s tests -v` passed 11/11; `python -m compileall -q aion tests` passed; inline cockpit JS extracted to `/tmp/aion-cockpit-check.js` and `node --check` passed; all three contract files parsed as JSON. CLI `demo` created 21 synthetic observations; `verify` reported 21 verified events with head `7c2318e38cba1ce4648860aeaa613d6ca461a5cee98982d9ff90387258967064`. A `frame` plus `export_views` check confirmed all four packets retain `synthetic: true` and `execution_authorized: false`. No real-data acceptance, browser screenshot or live integration has been run.

## Ownership and known constraints

- The accessible public Icarus checkout was `main` at `007e701`; its isolated ML branch was `codex/ml-d9d4db8` at `e89acba`. This repository does not merge either branch.
- DAEDALUS, ATHENA and ARGUS were reviewed through saved 2026-09-23 handoff packages, not the current private Claude Code working trees. Their interface shapes require confirmation against live commits before linking adapters.
- The two current CSV clones have ten ZIP archives and 659 usable CSV members; this is not verified as the owner's expected 800+ authoritative corpus. The new archive includes ETHUSD, which `Icarus/ASTRA_DO_NOT.md` excludes from model and engine work. AION's demo uses none of those files.
- `SourceSpec` declarations require human/provider review. A digest and a text provenance reference alone do not authenticate licensed market data.
- `Observation.ingested_ns` is supplied by the caller; a production adapter must use a trusted receipt clock and preserve provider proof.
- Book replay currently supports reviewed snapshots and absolute `set/delete` depth updates. Venue-specific incremental semantics and trades/corrections need their own adapters.
- Depth streams require contiguous source sequences. Their gaps and recovery transitions are stored with availability times, so old frames keep their prior quality state. Corrections on sequenced streams are rejected until a provider-specific semantics review.
- Scenario outputs are deterministic stress views, not causal proof or alternative executable fills.
- Browser access to the existing public and private GitHub repositories is confirmed, but a git CLI write credential and remote publication of AION have not been verified. The local source remains unpublished until a verified remote commit; the handoff ZIP is persisted separately.

## Next owner-aligned work

1. Reconcile current Claude Code work and live commits in all four sibling repos. Do not silently overwrite their contracts.
2. Review one real source manifest and implement its provider-specific availability, correction and sequence adapter with tests. Keep licensed raw data outside git.
3. Validate a decision-time replay against a recorded Icarus paper session; compare frame hashes, bar completion and settlement timing.
4. Implement versioned consumer adapters only after owners accept contract mappings; keep them read-only.
5. Record evidence and tests here, then submit separate reviewed changes to each sibling repo.


## 2026-10-25 ownership notice

At the owner's request, Codex added `LICENSE.md` (proprietary, all rights reserved) and a `README.md` licensing link. Reuse requires written permission subject to law, GitHub terms, third-party terms and prior valid grants. Fresh GitHub file reads verified the complete notice and README link after publication. No runtime tests were needed for these documentation-only changes. No scientific or interface rule changed. A notice cannot prevent copying or revoke existing valid permissions; third-party data rights remain separate.


## 2026-10-25 neutral presentation and explicit reuse warning

At the owner's request and selected neutral presentation, Codex changed `README.md` to a generic Maintainer workspace landing page with a prominent ownership warning and preserved the complete previous README inside expandable maintainer documentation. `LICENSE.md` now expressly grants no public personal-use/noncommercial evaluation license and describes remedies potentially available for infringement. Statutory exceptions, GitHub viewing/forking rights, third-party terms and prior valid permissions remain preserved. No popup can run merely from a GitHub ZIP download or clone. Public code/history remain searchable; this presentation is not access control. Repository names, URLs, code and workflows are unchanged. Verification: exact fresh GitHub readback of both files across all eleven related repositories; no runtime tests needed for documentation-only changes. No scientific/interface rule changed.
