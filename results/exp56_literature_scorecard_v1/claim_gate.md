# Claim Gate

- Date: 2026-03-28
- Frozen baseline: `exp55_operator_aware_family_redesign_v2` / `OPERATOR_AWARE_FAMILY_REDESIGN_V2`
- Frozen baseline commit: `a8dca766f6689073be4b49b68af39d0348756061`

## Current Status
- Claim allowed: **Yes**
- Reason: all mandatory comparator rows are closed, the accepted local clean rerun passed, and one outside Windows rerun note matched.

## Baseline Snapshot
- Exact across all checked pools: `True`
- Spill16 same-model lead range: `0.002x` to `0.003x`
- Spill16 capacity range: `1.436x` to `1.475x`
- Spill14 zero-hot-materialization pools: `3`

## Exact Tier
- `LCP`: `subsumed_with_evidence` — Exp59 corrected LCP to use the paper's fixed 512B/1KB/2KB/4KB physical-page allocation sizes, which closes the earlier capacity crossover; Exp55 is now non-worse on the unchanged long pools, and the remaining LCP caveats are bounded conservative details around metadata caching and exception-slot slack.
- `COMPRESSO`: `subsumed_with_evidence` — Exp58 tightened the Compresso proxy with a bounded metadata-cache model, BPC-aligned 0/8/32/64 bins, and eviction-driven shrink repacks; Exp55 is now non-worse on the unchanged long pools, so Compresso is closed as an evidence-backed subsumed proxy row.
- `DMU`: `subsumed_with_evidence` — Exp64 selected `EXP64_CHUNK_LZ_512` and removed the remaining DMU capacity crossover on the unchanged long pools with one bounded chunk-local exact LZ architecture while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations.
- `DYLECT`: `subsumed_with_evidence` — Exp61 added a bounded DyLeCT translation-surface proxy with an 8B unified CTE per page, a 2-bit pre-gathered short-CTE table, 5-bit access counters, a 128KB single CTE cache, and explicit ML0/ML1/ML2 translation-update counting. On the unchanged long pools, Exp55 stays non-worse on effective capacity, bytes touched, hot materialization, and promotion rate, so DyLeCT closes as evidence-backed subsumption.

## Operator-Aware Tier
- `ZIPSERV`: `subsumed_with_evidence` — Exp65 built a bounded ZipServ operator-surface proxy on the unchanged long pools and existing RAMLab word-operator surface. Once fused read execution, bounded operator-state overhead, and changed-write full-page fallback are charged directly, Exp55 stays non-worse on bytes touched and materialization avoidance, and Exp64 stays non-worse on bytes touched, materialization avoidance, operator coverage, and effective capacity.
- `BARYON`: `subsumed_with_evidence` — Exp66 converted Baryon from a paper-only row into a bounded staged hybrid-memory proxy, Exp69 kept the first operator-aware narrowing pass, and Exp70 then added one larger staged exact chunk-archive program with local page directories, a bounded local compressed commit cache, and lazy chunk writeback on eviction. On the unchanged long pools that redesign is exact, keeps deterministic lookup, direct updates, and fused Tier B support, clears the remaining Baryon fast-tier capacity crossover on every pool, and avoids Baryon's full-page materialization path while also reducing staged movement. Baryon still keeps a lower bytes-touched proxy, but the remaining difference is now a bounded tradeoff rather than a blocking capacity gap.
- `ZIPCXL`: `subsumed_with_evidence` — Exp67 converted ZipCXL into a bounded tiered-CXL proxy, and Exp69 then added one scorecard-linked operator-aware redesign that keeps exactness, deterministic lookup, direct updates, fused Tier B support, and zero staged or remote movement. On the unchanged long pools the kept Exp69 adaptive 1KiB hot / 4KiB cold chunk family now clears the remaining ZipCXL capacity crossover while still touching far fewer bytes and avoiding ZipCXL's whole-page remote writeback fallback.
- `ARCHER`: `subsumed_with_evidence` — Exp68 built a bounded Archer grouped-page proxy on the unchanged long pools with workload-local correlated groups, adaptive 1/2/4/8-page placement, grouped metadata overhead, handle-plus-vhandle lookup indirection, and whole-group swap-cache faults. Once grouped-page lookup, metadata, dirty group recompression, and full-group materialization costs are charged directly, Exp55 stays non-worse on bytes touched and materialization avoidance, and Exp64 stays non-worse on bytes touched, materialization avoidance, and effective capacity.

## External Validation
- Accepted local clean rerun: passed from `/Users/ahsadin/Documents/RAMLab/results/exp71_external_validation_pack_v1/`.
- Manifest commands: `5/5` passed.
- Reproduced expected files: `4/4` matched byte-for-byte.
- Tolerance rules: passed.
- Outside validation note: `MATCHED` from `results/exp72_outside_validation_intake_v1/outside_reviewer_note.json`.
- Outside validation scope: one matching Windows rerun on a separate machine; useful compatibility evidence, not an independent audit.
- Outside validation environment: Windows PowerShell on an MSI host with Python 3.13.5. WSL2 was unavailable, so validation used a non-admin user-local `make` shim in `C:\Users\Danish Khan\AppData\Local\Microsoft\WindowsApps`.
- Outside validation notes: After fixing the local `make` environment and two narrow cross-platform repo issues (POSIX path comparison in `test_literature_scorecard_v1.py` and LF-stable text/JSON output for the literature scorecard), all five manifest commands passed. This one Windows rerun reproduced the four expected `exp56` files and matched the accepted SHA256 values from Exp71.

## Supersession Checklist
- mandatory comparator rows closed: `passed`
- keep the baseline exact and reproducible: `passed`
- pass the external validation manifest from `/Users/ahsadin/Documents/RAMLab/projects/literature_supersession_v1/00_admin/external_validation_manifest_v1.json`: `passed`
- attach one outside rerun note that records `MATCHED`, `MISMATCHED`, or `PARTIAL`: `passed`
