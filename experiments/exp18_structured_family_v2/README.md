# Experiment 18 README

## Hypothesis
If the remaining structured collapses mainly need one more bounded wide local delta slot, then `STRUCTURED_DELTA_V2` should extend live compressed lifetime on the checked structured pages.

## Design
- Keep the guarded selector fixed.
- Add one extra bounded wide local delta slot to the structured family.
- Reuse the checked updates, mixed traces, and pool mixes.

## Metrics
- exact correctness
- compressed lifetime
- effective capacity multiplier
- structured collapse patterns removed or remaining

## Failure modes
- v2 does not improve over v1
- split stacks do not gain anything measurable
- the structured requirements need a deeper revision

## Exit criteria
- Save machine-readable outputs under `results/exp18_structured_family_v2/`.
- Refresh `experiments/exp18_structured_family_v2/REPORT_2026-03-25.md`.

**What did we learn that changes the next experiment?**
