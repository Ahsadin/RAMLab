# Experiment 24 README

## Hypothesis
If the Exp23 winner is robust, then holding the stack fixed should preserve exactness and live compressed residency on broader existing pages and bounded-relevant adversarial spill-heavy pages.

## Design
- Keep the selector fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V3_SPILL8` fixed.
- Compare the fixed winner against the requested baselines on broader existing pages, adversarial spill-heavy pages, and larger page pools.

## Metrics
- exact correctness
- compressed lifetime on updates and mixed traces
- effective capacity multiplier on larger pools
- routed-compressed hit rate
- RAW fallback rate
- newly exposed failure modes

## Failure modes
- broader existing pages expose a new selector or route failure
- adversarial spill-heavy pages exceed the fixed irregular spill budget
- larger pools erase the Exp23 capacity gain

## Exit criteria
- Save machine-readable outputs under `results/exp24_broader_validation_v1/`.
- Refresh `experiments/exp24_broader_validation_v1/REPORT_2026-03-25.md`.
- Stop only after broader existing pages, adversarial extensions, and larger pools have all been checked.

**What did we learn that changes the next experiment?**
