# Experiment 27 README

## Hypothesis
If the Exp26 failure is still a bounded irregular spill-budget cliff, then the smallest acceptable `IRREGULAR_LINE_V5` release should remove the spill12 RAW promotions without harming the checked corpus, the broader existing pages, the older spill-heavy adversarial set, or the structured-boundary pages.

## Design
- Keep the selector fixed.
- Keep the structured family fixed.
- Keep `IRREGULAR_LINE_V4_SPILL12` as baseline.
- Search bounded spill-line candidates for `IRREGULAR_LINE_V5` only.

## Metrics
- exact correctness
- checked mixed-irregular compressed lifetime
- broader-existing RAW fallback rate
- older spill-heavy adversarial failure steps
- spill12 boundary failure steps
- larger-pool effective capacity multiplier

## Failure modes
- the candidate still leaves the spill12 RAW promotions
- the candidate regresses the checked corpus
- the candidate regresses the broader existing 34-page corpus
- the candidate regresses the older spill-heavy adversarial set
- the candidate regresses the structured-boundary pages

## Exit criteria
- Save machine-readable outputs under `results/exp27_irregular_boundary_v2/`.
- Refresh `experiments/exp27_irregular_boundary_v2/REPORT_2026-03-26.md`.
- Stop only after at least one bounded follow-up candidate has been tested if the first one is not enough.

**What did we learn that changes the next experiment?**
