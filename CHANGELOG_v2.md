# RAMLab v2 cleanup notes

This cleanup pass applied four scope and wording corrections to the charter:

1. Renamed the charter to **RAMLab Discovery Program for Exact, Addressable, Operable Memory Compression**.
2. Replaced broad “partially executed” wording with **direct-on-compressed** and **fused decode+op** language.
3. Tightened the Linux framing so `zram` and `zswap` are treated as motivation for effective-memory amplification, not as native byte-addressable compressed main memory.
4. Repositioned CRAM and PTMC as **bottleneck evidence** for metadata and line-location issues rather than direct proof of a future compressed-RAM replacement.

This pass also:
- removed UI-only markup from the standalone charter artifact
- added a literature-positioning note
- added a standalone discovery charter document
- added a `make package` target
- rebuilt the downloadable repo archives

## 2026-03-24 — Experiment 1 baselines

- added exact baseline page formats for `BASE_DELTA`, `DICT_TILE`, and `FIXED_SIZE_LINE`
- upgraded the benchmark harness so all six baseline formats run on one deterministic synthetic corpus
- added comparable metrics for compression ratio, metadata overhead, random read latency proxy, write amplification proxy, and RAW-promotion frequency
- saved Experiment 1 outputs under `results/exp01_baselines/`
- added the first Experiment 1 report under `experiments/exp01_baselines/`

## 2026-03-24 — Experiment 2 and 3 first pass

- added lightweight Browser and IDE byte-corpus collectors that write normalized run bundles under `data/traces/`
- added modeled event generation, page-feature extraction, and a rule-based taxonomy pass
- added a real-corpus baseline rerun path for `RAW`, `ZERO`, `RLE`, `BASE_DELTA`, `DICT_TILE`, and `FIXED_SIZE_LINE`
- saved new outputs under `results/exp02_trace_mining/` and `results/exp03_page_taxonomy/`
- added Experiment 2 and Experiment 3 reports under their experiment directories
