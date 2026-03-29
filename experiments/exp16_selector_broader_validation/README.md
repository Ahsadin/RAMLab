# Experiment 16: Selector Broader Validation

## Hypothesis

If the Exp15 guarded selector is genuinely good enough on the current corpus, then broader validation on the existing browser and IDE pages should show no remaining harmful routes, no false abstains on pages with target-family opportunity, and no loss of the checked split-family gain.

## Design

- Keep the Exp15 selector rules fixed in this study.
- Reuse all existing browser and IDE pages, plus the checked pointer-heavy, delta-heavy, and mixed-irregular pages already in the corpus.
- Compare against:
  - baseline `SELECTOR_SPLIT_V1`
  - Exp14 `byte_repeat_guard_0_50`
  - Exp15 `delta_route_repeat_guard_0_50`
  - checked-label `SPLIT_EXACT_V1` on the checked pages

## Metrics

- checked-page selector agreement
- checked pool deltas vs checked-label split
- broader abstain rate
- broader routed-compressed hit rate
- broader false abstains
- broader harmful routes
- broader static-pool effective capacity

## Failure modes

- Exp15 loses the checked split-family gain
- harmful routes return on the broader corpus
- false abstains appear on pages with target-family opportunity
- broader validation still points to more local selector tuning

## Exit criteria

- machine-readable outputs exist under `results/exp16_selector_broader_validation/`
- short report written in this directory
- negative results recorded clearly
