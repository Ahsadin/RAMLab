# Experiment 20 README

## Hypothesis
If the structured and irregular v2 families are both real improvements, then the refreshed split exact stack should materially beat the earlier split stack on the checked mixed pools.

## Design
- Keep the guarded selector fixed.
- Reuse the existing v2 split routing logic.
- Reuse the checked updates, mixed traces, and pool mixes.

## Metrics
- exact correctness
- compressed lifetime
- effective capacity multiplier
- refreshed split gain over the earlier split stack
- remaining collapse cases

## Failure modes
- refreshed split does not beat the earlier split stack
- exact correctness fails
- the best current split stack still does not look useful enough for RAM relief

## Exit criteria
- Save machine-readable outputs under `results/exp20_split_architecture_v2/`.
- Refresh `experiments/exp20_split_architecture_v2/REPORT_2026-03-25.md`.

**What did we learn that changes the next experiment?**
