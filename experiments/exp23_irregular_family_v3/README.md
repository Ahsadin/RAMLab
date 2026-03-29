# Experiment 23 README

## Hypothesis
If the remaining mixed-irregular collapses are bounded spill-line pressure, then a careful `IRREGULAR_LINE_V3` spill-budget search should either produce a measurable exact irregular win or prove that this bounded path is exhausted.

## Design
- Keep the guarded selector fixed.
- Keep taxonomy unchanged.
- Keep the structured family fixed at `STRUCTURED_DELTA_V3_SLOT8`.
- Search bounded spill-line candidates for `IRREGULAR_LINE_V3` and compare them against the current irregular v2 and refreshed split baselines.

## Metrics
- exact correctness
- mixed-irregular compressed lifetime on checked updates
- mixed-irregular compressed lifetime on checked mixed traces
- pool effective capacity multiplier
- refreshed guarded split deltas versus `REFRESHED_GUARDED_SPLIT_EXACT_V3_SLOT8`

## Failure modes
- the smallest bounded release only moves collapse a few steps later
- a larger bounded release clears one remaining pattern but not the full mixed-irregular envelope
- checked pool RAM-relief does not improve enough to matter

## Exit criteria
- Save machine-readable outputs under `results/exp23_irregular_family_v3/`.
- Refresh `experiments/exp23_irregular_family_v3/REPORT_2026-03-25.md`.
- Record failed bounded candidates, not only the winner.

**What did we learn that changes the next experiment?**
