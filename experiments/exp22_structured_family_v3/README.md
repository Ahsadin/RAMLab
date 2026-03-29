# Experiment 22 README

## Hypothesis
If the remaining structured collapses are bounded local-delta-width pressure, then a careful `STRUCTURED_DELTA_V3` slot-count search should either produce a measurable exact structured win or prove that this bounded path is exhausted.

## Design
- Keep the guarded selector fixed.
- Keep taxonomy unchanged.
- Keep the irregular family fixed at `IRREGULAR_LINE_V2`.
- Search bounded slot-count candidates for `STRUCTURED_DELTA_V3` and compare them against the current v2 baselines.

## Metrics
- exact correctness
- structured compressed lifetime on checked updates
- structured compressed lifetime on checked mixed traces
- pool effective capacity multiplier
- refreshed split and refreshed guarded split deltas versus the current v2 stack

## Failure modes
- the smallest bounded release only moves collapse a few steps later
- a larger bounded release improves one pattern but not the remaining structured envelope
- checked pool RAM-relief does not improve enough to matter

## Exit criteria
- Save machine-readable outputs under `results/exp22_structured_family_v3/`.
- Refresh `experiments/exp22_structured_family_v3/REPORT_2026-03-25.md`.
- Record failed bounded candidates, not only the winner.

**What did we learn that changes the next experiment?**
