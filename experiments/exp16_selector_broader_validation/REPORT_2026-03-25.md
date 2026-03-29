# Experiment 16 Report — 2026-03-25

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes. The guarded selector still looks useful on the broader existing corpus because it avoids harmful routes without giving up the few pages that really should stay in a target family.
2. Progress level: strong narrow progress.
3. What worked in simple words? The Exp15 selector kept the checked split-family result unchanged, left broader-pool capacity flat, and improved route quality: harmful routes stayed at `0`, false abstains stayed at `0`, and routed-compressed hit rate rose from `0.154` under baseline to `1.000`.
4. What still does not work? The evidence is still narrow because the broader corpus is only the existing browser and IDE pages, and the selector now proves safety mostly by abstaining on most non-target pages.
5. What is the real story so far? On the current corpus, selector tuning now looks basically done. The guarded selector no longer makes obviously harmful routing mistakes, but that does not prove broad generalization. The program can likely stop tuning these rules for now and shift attention back to broader validation data and the unchanged format-level collapse envelope.

## Hypothesis
If the Exp15 guarded selector is genuinely good enough on the current corpus, then broader validation on the existing browser and IDE pages should show no remaining harmful routes, no false abstains on pages with target-family opportunity, and no loss of the checked split-family gain.

## Design
- Keep the Exp15 selector rules fixed in this study.
- Reuse all existing browser and IDE pages, plus the checked pointer-heavy, delta-heavy, and mixed-irregular pages already in the corpus.
- Compare baseline `SELECTOR_SPLIT_V1`, Exp14 `byte_repeat_guard_0_50`, and Exp15 `delta_route_repeat_guard_0_50`.
- Use the checked pools for the exact split-family reference comparison, and use static broader page populations for the broader capacity view.

## Metrics
- checked-page selector agreement
- checked pool deltas vs checked-label `SPLIT_EXACT_V1`
- broader abstain rate
- broader routed-compressed hit rate
- broader false abstains on pages with target-family opportunity
- broader harmful routes
- static broader-pool effective capacity multiplier

## Failure modes
- Exp15 loses the checked split-family gain
- harmful routes return on the broader corpus
- false abstains appear on pages with real target-family opportunity
- broader validation shows the selector still needs more local tuning

## Exit criteria
- Machine-readable Exp16 outputs exist under `results/exp16_selector_broader_validation/`: met.
- Negative results remain visible: met.

## Checked reference comparison
- `baseline`: checked agreement `1.000`, worst checked-pool delta vs checked-label split `+0.000x`, and worst checked-pool delta vs Exp15 `+0.000x`.
- `byte_repeat_guard_0_50`: checked agreement `1.000`, worst checked-pool delta vs checked-label split `+0.000x`, and worst checked-pool delta vs Exp15 `+0.000x`.
- `delta_route_repeat_guard_0_50`: checked agreement `1.000`, worst checked-pool delta vs checked-label split `+0.000x`, and worst checked-pool delta vs Exp15 `+0.000x`.

## Broader off-target routing quality
- `baseline`: abstain `0.071`, routed-compressed hit rate `0.154`, false abstains `0`, and harmful routes `22`.
- `byte_repeat_guard_0_50`: abstain `0.536`, routed-compressed hit rate `0.308`, false abstains `0`, and harmful routes `9`.
- `delta_route_repeat_guard_0_50`: abstain `0.857`, routed-compressed hit rate `1.000`, false abstains `0`, and harmful routes `0`.

## Broader static pool capacity
- `baseline` / `browser_ide_all_pages`: capacity `1.119x`, routed compressed `4`, routed RAW fallbacks `22`, false abstains `0`.
- `baseline` / `browser_ide_non_target_pages`: capacity `1.0x`, routed compressed `0`, routed RAW fallbacks `22`, false abstains `0`.
- `baseline` / `existing_corpus_all_pages`: capacity `1.244x`, routed compressed `10`, routed RAW fallbacks `22`, false abstains `0`.
- `byte_repeat_guard_0_50` / `browser_ide_all_pages`: capacity `1.119x`, routed compressed `4`, routed RAW fallbacks `9`, false abstains `0`.
- `byte_repeat_guard_0_50` / `browser_ide_non_target_pages`: capacity `1.0x`, routed compressed `0`, routed RAW fallbacks `9`, false abstains `0`.
- `byte_repeat_guard_0_50` / `existing_corpus_all_pages`: capacity `1.244x`, routed compressed `10`, routed RAW fallbacks `9`, false abstains `0`.
- `delta_route_repeat_guard_0_50` / `browser_ide_all_pages`: capacity `1.119x`, routed compressed `4`, routed RAW fallbacks `0`, false abstains `0`.
- `delta_route_repeat_guard_0_50` / `browser_ide_non_target_pages`: capacity `1.0x`, routed compressed `0`, routed RAW fallbacks `0`, false abstains `0`.
- `delta_route_repeat_guard_0_50` / `existing_corpus_all_pages`: capacity `1.244x`, routed compressed `10`, routed RAW fallbacks `0`, false abstains `0`.

## Conservative conclusion
Broader validation on the current existing corpus still supports the guarded selector. The Exp15 rule set keeps the checked split-family gain, avoids harmful routes, and does not abstain away the few pages with real target-family opportunity. That means the next bottleneck is more likely broader selector generalization data or the unchanged format-level collapse envelope, not more tuning of these local repeat guards.

**What did we learn that changes the next experiment?**
