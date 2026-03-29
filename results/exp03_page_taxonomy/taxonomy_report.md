# Experiment 3 Taxonomy Report

This report combines page-family classification with exact baseline evidence from the collected Browser, IDE, pointer-heavy, and delta-heavy fixture runs.

## Family distribution

| Family | Pages | Fraction | Best Exact Baseline |
| --- | ---: | ---: | --- |
| delta-friendly | 4 | 0.125 | BASE_DELTA |
| pointer-rich | 4 | 0.125 | BASE_DELTA |
| repeated-structure | 11 | 0.344 | DICT_TILE |
| sparse-bitmap | 4 | 0.125 | DICT_TILE |
| tokenizable-text-code | 4 | 0.125 | DICT_TILE |
| zero-heavy | 5 | 0.156 | RLE |

## Saved example pages

| Family | Run | Sample Page |
| --- | --- | --- |
| delta-friendly | delta_heavy_fixture_run | pages/delta-heavy_delta_stream_bin_0000_e47dde433c79.bin |
| pointer-rich | pointer_heavy_fixture_run | pages/pointer-heavy_pointer_table_bin_0000_d21d3d37fe28.bin |
| repeated-structure | browser_fixture_run | pages/browser_Cache_cache_block_bin_0004_831e7b5e0bdf.bin |
| sparse-bitmap | browser_fixture_run | pages/browser_History_visits_log_0004_580af841a18a.bin |
| tokenizable-text-code | browser_fixture_run | pages/browser_Cache_cache_block_bin_0000_6fd15e3d4a96.bin |
| zero-heavy | browser_fixture_run | pages/browser_IndexedDB_zero_state_bin_0000_dbfa51563519.bin |

## What is now better supported

- The checked-in corpus now includes dedicated pointer-heavy and delta-heavy runs.
- The saved example pages for `pointer-rich` and `delta-friendly` now come from those dedicated runs.

## What remains unverified

- Access timing and hot/cold behavior are still modeled rather than measured from live memory traces.
- The label rules are still a small first-pass heuristic over a curated corpus.
