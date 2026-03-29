# Experiment 19 README

## Hypothesis
If the remaining irregular collapses mainly need one more bounded spill line, then `IRREGULAR_LINE_V2` should extend live compressed lifetime on the checked irregular pages.

## Design
- Keep the guarded selector fixed.
- Add one extra bounded spill line to the irregular family.
- Reuse the checked updates, mixed traces, and pool mixes.

## Metrics
- exact correctness
- compressed lifetime
- effective capacity multiplier
- irregular collapse patterns removed or remaining

## Failure modes
- v2 does not improve over v1
- split stacks do not gain anything measurable
- the irregular requirements need a deeper revision

## Exit criteria
- Save machine-readable outputs under `results/exp19_irregular_family_v2/`.
- Refresh `experiments/exp19_irregular_family_v2/REPORT_2026-03-25.md`.

**What did we learn that changes the next experiment?**
