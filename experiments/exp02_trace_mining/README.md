# Experiment 2 Trace Collection and Mining

## Status
Implemented lightweight first pass as of 2026-03-24.

## Hypothesis
Real byte corpora plus modeled access events are enough to build the first reusable trace bundle for Browser and IDE workloads.

## Design
- One normalized run bundle under `data/traces/<run_id>/`.
- Browser and IDE collectors read exported directories, not live process memory.
- Files are split into 4096-byte pages and final partial pages are zero-padded.
- Each page gets deterministic `alloc`, `read`, and bounded `write` events.
- Page summaries store reproducibility fields and pre-taxonomy features.

## Metrics
- page count
- event count
- read count
- write count
- average entropy
- average zero fraction
- average read rate
- average write rate

## Failure modes
- page samples are too weak to support useful taxonomy
- modeled events are too simplistic to separate hot/cold behavior
- bundles are not reproducible from saved commands/config

## Exit criteria
- Browser and IDE runs complete end to end
- normalized bundles exist under `data/traces/`
- machine-readable summaries exist under `results/exp02_trace_mining/`
- short report recorded in this directory

## Artifacts
- `data/traces/browser_fixture_run/`
- `data/traces/ide_fixture_run/`
- `results/exp02_trace_mining/collection_summary.csv`
- `results/exp02_trace_mining/collection_report.md`
- `experiments/exp02_trace_mining/REPORT_2026-03-24.md`

## Commands

```bash
make trace
make realworld
make report-realworld
```

## Report location
- `experiments/exp02_trace_mining/REPORT_2026-03-24.md`
