# Experiment 28 README

## Hypothesis
If the Exp27 winner is broad enough for the next study, then holding the stack fixed should keep exactness and useful compressed residency across the full existing repo corpus, a broader structured slot8 boundary set, a broader spill14 irregular frontier set, and larger mixed pools.

## Design
- Keep the selector fixed.
- Keep the taxonomy fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V5_SPILL14` fixed.
- Compare only the requested direct and split baselines.

## Metrics
- exact correctness
- compressed lifetime on updates and mixed traces
- effective capacity multiplier on larger pools
- routed-compressed hit rate
- RAW fallback rate
- newly exposed stack-level cliffs

## Failure modes
- the winner fails on broader existing pages
- broadened structured slot8 pages expose a new local-delta cliff
- broadened spill14 irregular frontier pages expose the next spill cliff
- larger mixed pools erase the winner's useful capacity gain

## Exit criteria
- Save machine-readable outputs under `results/exp28_stack_broader_v3/`.
- Refresh `experiments/exp28_stack_broader_v3/REPORT_2026-03-26.md`.
- Stop only after the broader existing corpus, the broadened adversarial sets, and the larger mixed pools have all been checked.

**What did we learn that changes the next experiment?**
