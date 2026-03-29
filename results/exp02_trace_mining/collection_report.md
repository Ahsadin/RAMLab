# Experiment 2 Collection Report

This report covers lightweight real-byte collection with modeled events. It is a discovery artifact, not a claim of live memory telemetry.

## Workload summary

| Run | Workload | Pages | Events | Reads | Writes | Avg Entropy | Avg Zero Fraction |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| browser_fixture_run | browser | 17 | 69 | 42 | 10 | 3.192 | 0.343 |
| ide_fixture_run | ide | 11 | 43 | 25 | 7 | 2.630 | 0.555 |
| pointer_heavy_fixture_run | pointer-heavy | 2 | 4 | 2 | 0 | 2.979 | 0.524 |
| delta_heavy_fixture_run | delta-heavy | 2 | 4 | 2 | 0 | 2.882 | 0.630 |

## What is still modeled

- Events are deterministic workload models, not captured live process-memory traces.
- Hot and cold labels still come from fixed file-role rules.
