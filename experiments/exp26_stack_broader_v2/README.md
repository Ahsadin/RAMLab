# Experiment 26 README

## Hypothesis
If the Exp25 winner is ready for the next study, then holding the fixed stack should keep exactness and live compressed residency across broader existing pages, new structured boundary pages, new irregular boundary pages, and larger mixed pools.

## Design
- Keep the selector fixed.
- Keep the structured family fixed at `STRUCTURED_DELTA_V3_SLOT8`.
- Keep the irregular family fixed at `IRREGULAR_LINE_V4_SPILL12`.
- Compare the fixed Exp25 winner stack against the requested direct and split baselines only.

## Metrics
- exact correctness
- compressed lifetime on updates and mixed traces
- effective capacity multiplier on larger pools
- routed-compressed hit rate
- RAW fallback rate
- newly exposed stack-level cliffs

## Failure modes
- broader existing pages expose a new fixed-stack failure
- structured slot8 boundary pages expose a new local-delta cliff
- irregular spill12 boundary pages expose the next spill cliff
- larger pools erase the Exp25 fixed-stack gain

## Exit criteria
- Save machine-readable outputs under `results/exp26_stack_broader_v2/`.
- Refresh `experiments/exp26_stack_broader_v2/REPORT_2026-03-26.md`.
- Stop only after broader existing pages, new adversarial boundary pages, and larger pools have all been checked.

**What did we learn that changes the next experiment?**
