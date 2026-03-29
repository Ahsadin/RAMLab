# Experiment 14: Selector Guard V1

## Hypothesis

If the harmful off-target `mixed-irregular` routes mainly come from repeated-structure browser and IDE pages, then one bounded `byte_repeat_fraction` guard should turn those routes into protective abstains without reducing the checked split-family RAM-relief result.

## Design

- Keep the Exp12 baseline selector thresholds unchanged.
- Add one optional guard to the `mixed-irregular` rule only: `byte_repeat_fraction <= 0.5`.
- Reuse only already-collected page-summary features.
- Compare against:
  - baseline `SELECTOR_SPLIT_V1`
  - `delta_min_0_90`
  - `irregular_delta_max_0_05`
  - checked-label `SPLIT_EXACT_V1`

## Metrics

- checked-page selector agreement
- checked pool effective capacity multiplier
- checked average useful compressed lifetime per page
- off-target abstain rate
- harmful off-target irregular routes
- routed RAW fallbacks

## Failure modes

- the guard hurts checked mixed-irregular coverage
- checked pool RAM-relief drops
- off-target protection does not improve enough to matter
- abstain grows mainly by leaving real capacity on the table

## Exit criteria

- machine-readable outputs exist under `results/exp14_selector_guard_v1/`
- short report written in this directory
- negative results recorded clearly
