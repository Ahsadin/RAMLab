# Experiment 56 Report — 2026-03-27

## Plain-Language Summary
Exp56 freezes Exp55 and turns the project into a literature-grade comparison program.
The current kept baseline now has evidence-backed comparator coverage across the full mandatory set, and one outside Windows rerun matched.
The current scorecard records `0` open gaps across the mandatory comparator set, and one outside Windows rerun now matches, so the bounded claim gate is allowed.

## Frozen Baseline
- experiment: `exp55_operator_aware_family_redesign_v2`
- model: `OPERATOR_AWARE_FAMILY_REDESIGN_V2`
- commit: `a8dca766f6689073be4b49b68af39d0348756061`
- spill16 capacity range: `1.436x` to `1.475x`
- spill16 same-model lead range: `0.002x` to `0.003x`

## Comparator Set
- `LCP` / `exact_compressed_memory` / `runnable_adapter` / `subsumed_with_evidence`: Exp59 corrected LCP to use the paper's fixed 512B/1KB/2KB/4KB physical-page allocation sizes, which closes the earlier capacity crossover; Exp55 is now non-worse on the unchanged long pools, and the remaining LCP caveats are bounded conservative details around metadata caching and exception-slot slack.
- `COMPRESSO` / `exact_compressed_memory` / `proxy_adapter` / `subsumed_with_evidence`: Exp58 tightened the Compresso proxy with a bounded metadata-cache model, BPC-aligned 0/8/32/64 bins, and eviction-driven shrink repacks; Exp55 is now non-worse on the unchanged long pools, so Compresso is closed as an evidence-backed subsumed proxy row.
- `DMU` / `exact_compressed_memory` / `proxy_adapter` / `subsumed_with_evidence`: Exp64 selected `EXP64_CHUNK_LZ_512` and removed the remaining DMU capacity crossover on the unchanged long pools with one bounded chunk-local exact LZ architecture while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations.
- `DYLECT` / `exact_compressed_memory` / `proxy_adapter` / `subsumed_with_evidence`: Exp61 added a bounded DyLeCT translation-surface proxy with an 8B unified CTE per page, a 2-bit pre-gathered short-CTE table, 5-bit access counters, a 128KB single CTE cache, and explicit ML0/ML1/ML2 translation-update counting. On the unchanged long pools, Exp55 stays non-worse on effective capacity, bytes touched, hot materialization, and promotion rate, so DyLeCT closes as evidence-backed subsumption.
- `ZIPSERV` / `operator_aware` / `proxy_adapter` / `subsumed_with_evidence`: Exp65 built a bounded ZipServ operator-surface proxy on the unchanged long pools and existing RAMLab word-operator surface. Once fused read execution, bounded operator-state overhead, and changed-write full-page fallback are charged directly, Exp55 stays non-worse on bytes touched and materialization avoidance, and Exp64 stays non-worse on bytes touched, materialization avoidance, operator coverage, and effective capacity.
- `BARYON` / `operator_aware` / `proxy_adapter` / `subsumed_with_evidence`: Exp66 converted Baryon from a paper-only row into a bounded staged hybrid-memory proxy, Exp69 kept the first operator-aware narrowing pass, and Exp70 then added one larger staged exact chunk-archive program with local page directories, a bounded local compressed commit cache, and lazy chunk writeback on eviction. On the unchanged long pools that redesign is exact, keeps deterministic lookup, direct updates, and fused Tier B support, clears the remaining Baryon fast-tier capacity crossover on every pool, and avoids Baryon's full-page materialization path while also reducing staged movement. Baryon still keeps a lower bytes-touched proxy, but the remaining difference is now a bounded tradeoff rather than a blocking capacity gap.
- `ZIPCXL` / `operator_aware` / `proxy_adapter` / `subsumed_with_evidence`: Exp67 converted ZipCXL into a bounded tiered-CXL proxy, and Exp69 then added one scorecard-linked operator-aware redesign that keeps exactness, deterministic lookup, direct updates, fused Tier B support, and zero staged or remote movement. On the unchanged long pools the kept Exp69 adaptive 1KiB hot / 4KiB cold chunk family now clears the remaining ZipCXL capacity crossover while still touching far fewer bytes and avoiding ZipCXL's whole-page remote writeback fallback.
- `ARCHER` / `operator_aware` / `proxy_adapter` / `subsumed_with_evidence`: Exp68 built a bounded Archer grouped-page proxy on the unchanged long pools with workload-local correlated groups, adaptive 1/2/4/8-page placement, grouped metadata overhead, handle-plus-vhandle lookup indirection, and whole-group swap-cache faults. Once grouped-page lookup, metadata, dirty group recompression, and full-group materialization costs are charged directly, Exp55 stays non-worse on bytes touched and materialization avoidance, and Exp64 stays non-worse on bytes touched, materialization avoidance, and effective capacity.

## Conservative Conclusion
The project now has a kept engineering baseline, a fully evidence-backed mandatory comparator table, a passing accepted local rerun, and one matching outside Windows rerun note.
The next step should be packaging, communication, and any follow-on research program rather than more scorecard-linked gap-closing work.

**What did we learn that changes the next experiment?**
Exp57 through Exp72 closed every mandatory scorecard row, passed the accepted local clean rerun, and attached one matching outside Windows rerun note, so the supersession program should now move to communication, packaging, and the next research track rather than more literature-gap work.
