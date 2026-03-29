# Experiment 1 Baselines

## Status
Implemented baseline snapshot as of 2026-03-24.

## Hypothesis
A small set of exact, bounded baseline page formats can be implemented with deterministic lookup and fail-closed RAW fallback, and those baselines can be compared on the same synthetic corpus before any novelty claim is made.

## Design
- Page size: 4096 bytes.
- Corpus families: `zero`, `repeated`, `delta`, `line_delta`, `dictionary`, `sparse`, `random`.
- Baseline formats: `RAW`, `ZERO`, `RLE`, `BASE_DELTA`, `DICT_TILE`, `FIXED_SIZE_LINE`.
- Every format exposes `compress`, `read`, `write`, `stats`, and `decompress`.
- Compression, metadata, and read metrics are captured from the initial compressed state.
- Write amplification and promotion are measured after the same small structured write probes for every format.
- Any page that no longer fits its format promotes safely to RAW.

## Metrics
- compression ratio
- metadata overhead
- random read latency proxy
- write amplification proxy
- promotion-to-RAW frequency

## Failure modes
- a format only works on one synthetic family
- metadata cost erases the storage gain
- random-read proxy is too high to be plausible
- small writes force immediate RAW promotion
- the format needs full-page decompression as its normal read path

## Exit criteria
- all baseline formats run on the same corpus
- round-trip correctness and update tests pass
- benchmark outputs are saved under `results/exp01_baselines/`
- a short report records wins, regressions, and next-step learning

## Artifacts
- `results/exp01_baselines/benchmark_results.csv`
- `results/exp01_baselines/benchmark_report.md`
- `experiments/exp01_baselines/REPORT_2026-03-24.md`

## Commands

```bash
make test
make benchmark
make report
```

## Report location
- `experiments/exp01_baselines/REPORT_2026-03-24.md`
