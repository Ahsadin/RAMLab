# Page Taxonomy

This document explains the current Experiment 3 page labels in plain language.

Scope limits:
- This taxonomy is exact-only. It does not mix in approximate methods.
- It is a small rule-based first pass over checked-in fixture corpora.
- It is meant to guide later operator experiments, not to make broad claims about all workloads.

## How classification works

Each saved 4096-byte page gets a few simple measurements:
- `zero_fraction`: how much of the page is zero bytes
- `byte_repeat_fraction`: how much of the page repeats in 8-byte chunks
- `word_delta_score`: how often nearby 8-byte words differ by only a small signed delta
- `pointer_density_estimate`: how often 8-byte words look like aligned pointer-like values
- `ascii_fraction`: how much of the page is printable text
- `entropy`: a simple byte-mix score

The classifier is ordered. Earlier rules win.

## Labels and thresholds

| Label | Rule | Checked-in example page |
| --- | --- | --- |
| `zero-heavy` | `zero_fraction >= 0.95` | `data/traces/browser_fixture_run/pages/browser_IndexedDB_zero_state_bin_0000_dbfa51563519.bin` |
| `sparse-bitmap` | `zero_fraction >= 0.75` and `entropy <= 2.5` | `data/traces/browser_fixture_run/pages/browser_History_visits_log_0004_580af841a18a.bin` |
| `pointer-rich` | `pointer_density_estimate >= 0.5` | `data/traces/pointer_heavy_fixture_run/pages/pointer-heavy_pointer_table_bin_0000_d21d3d37fe28.bin` |
| `delta-friendly` | `word_delta_score >= 0.8` after the earlier zero/sparse/pointer checks | `data/traces/delta_heavy_fixture_run/pages/delta-heavy_delta_stream_bin_0000_e47dde433c79.bin` |
| `repeated-structure` | `byte_repeat_fraction >= 0.55` | `data/traces/browser_fixture_run/pages/browser_Cache_cache_block_bin_0004_831e7b5e0bdf.bin` |
| `tokenizable-text-code` | `ascii_fraction >= 0.8` and `3.0 <= entropy <= 6.8` | `data/traces/browser_fixture_run/pages/browser_Cache_cache_block_bin_0000_6fd15e3d4a96.bin` |
| `incompressible` | fallback when no earlier rule matches | no checked-in example page in the current curated corpus |

## Notes on the two new families

The smallest useful change in this update was to tighten `pointer-rich` so it requires `pointer_density_estimate >= 0.5`.

Why that matters:
- the dedicated pointer fixture has `pointer_density_estimate = 1.0` and still lands in `pointer-rich`
- the dedicated delta fixture has `pointer_density_estimate = 0.0` and `word_delta_score = 1.0`, so it lands in `delta-friendly`
- this keeps the two checked-in example families separate without redesigning the rest of the taxonomy

## Current interpretation

This taxonomy is useful for triage:
- `pointer-rich` and `delta-friendly` both point toward exact line-based baselines such as `BASE_DELTA` and `FIXED_SIZE_LINE`
- `repeated-structure` and `tokenizable-text-code` point toward `DICT_TILE`
- `zero-heavy` and `sparse-bitmap` point toward `ZERO` or `RLE`, with write fragility called out separately

What is still unverified:
- whether these labels hold on larger real traces
- whether modeled read/write patterns match true runtime behavior closely enough for operator work
- whether later direct-on-compressed or fused decode+op experiments will need finer splits inside these families
