# Experiment 15: Structured Guard V1

## Hypothesis

If the remaining off-target structured failures are repeated delta-like pages, then one bounded `byte_repeat_fraction` guard on the `delta-friendly` route should remove those failures without hurting the checked structured pages.

## Design

- Keep the Exp14 irregular `byte_repeat_fraction <= 0.5` guard fixed.
- Add one new bounded guard only to the `delta-friendly` route: `byte_repeat_fraction <= 0.5`.
- Reuse only already-collected page-summary features.
- Compare against:
  - baseline `SELECTOR_SPLIT_V1`
  - Exp14 `byte_repeat_guard_0_50`
  - checked-label `SPLIT_EXACT_V1`

## Metrics

- checked-page selector agreement
- checked pool effective capacity multiplier
- checked average useful compressed lifetime per page
- off-target abstain rate
- routed RAW fallbacks
- delta-route RAW fallbacks

## Failure modes

- the delta-route guard hurts checked delta-friendly coverage
- checked pool RAM relief drops
- off-target routed RAW fallbacks remain
- abstain grows mainly by leaving real capacity on the table

## Exit criteria

- machine-readable outputs exist under `results/exp15_structured_guard_v1/`
- short report written in this directory
- negative results recorded clearly
