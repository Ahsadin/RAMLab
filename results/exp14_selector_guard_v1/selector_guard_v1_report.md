# Experiment 14 Report — 2026-03-25

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes. The selector now has one real protective guard that cuts off-target routing without reducing the checked split-family RAM-relief result.
2. Progress level: strong narrow progress.
3. What worked in simple words? A single `byte_repeat_fraction` guard on the irregular route kept the checked pool capacities unchanged while reducing off-target harmful irregular routes by `13` and routed RAW fallbacks by `13` versus baseline.
4. What still does not work? The selector still routes some browser and IDE pages into structured families that fall back to RAW, and the underlying page-format collapse points are unchanged.
5. What is the real story so far? The split selector can now defend itself against the repeated-structure pages that were falsely entering the irregular family, using one bounded deterministic guard from already-collected features. That makes the split path safer for live compressed residency, but it is still a narrow result on a small checked corpus and it does not yet solve broader off-target routing.

## Hypothesis
If the harmful off-target mixed-irregular routes mainly come from repeated-structure browser and IDE pages, then one bounded `byte_repeat_fraction` guard should turn those routes into protective abstains without losing the checked split-family gain.

## Design
- Keep the Exp12 baseline thresholds unchanged.
- Add only one optional guard to the `mixed-irregular` rule: `byte_repeat_fraction <= 0.5`.
- Reuse already-collected page-summary features only; do not add a learned model or a new page format.
- Compare the guarded selector against baseline `SELECTOR_SPLIT_V1`, the two best Exp13 full-gain threshold variants, and checked-label `SPLIT_EXACT_V1`.
- Measure checked-page behavior on the six split-family reference pages and off-target behavior on the broader browser and IDE pages.

## Metrics
- checked-page selector agreement
- checked pool effective capacity multiplier
- checked average useful compressed lifetime per page
- off-target abstain rate
- harmful off-target irregular routes
- routed RAW fallbacks
- protective abstains versus abstains that leave capacity on the table

## Failure modes
- the new guard harms checked mixed-irregular coverage
- pool-level split-family RAM relief drops against the checked-label split baseline
- off-target harmful routes do not fall enough to matter
- off-target abstain grows mainly by leaving real capacity on the table

## Exit criteria
- Machine-readable Exp14 outputs exist under `results/exp14_selector_guard_v1/`: met.
- Negative results remain visible: met.

## Checked-page comparison
- `baseline`: checked agreement `1.000`, balanced capacity `1.304x`, churn-heavy capacity `1.408x`, minimum useful lifetime `50.0` operations, and worst pool delta vs checked-label split `+0.000x`.
- `delta_min_0_90`: checked agreement `1.000`, balanced capacity `1.304x`, churn-heavy capacity `1.408x`, minimum useful lifetime `50.0` operations, and worst pool delta vs checked-label split `+0.000x`.
- `irregular_delta_max_0_05`: checked agreement `1.000`, balanced capacity `1.304x`, churn-heavy capacity `1.408x`, minimum useful lifetime `50.0` operations, and worst pool delta vs checked-label split `+0.000x`.
- `byte_repeat_guard_0_50`: checked agreement `1.000`, balanced capacity `1.304x`, churn-heavy capacity `1.408x`, minimum useful lifetime `50.0` operations, and worst pool delta vs checked-label split `+0.000x`.

## Off-target routing protection
- `baseline`: off-target abstain `0.071`, harmful irregular routes `13`, routed RAW fallbacks `22`, and protective abstains `2`.
- `delta_min_0_90`: off-target abstain `0.107`, harmful irregular routes `13`, routed RAW fallbacks `21`, and protective abstains `3`.
- `irregular_delta_max_0_05`: off-target abstain `0.107`, harmful irregular routes `12`, routed RAW fallbacks `21`, and protective abstains `3`.
- `byte_repeat_guard_0_50`: off-target abstain `0.536`, harmful irregular routes `0`, routed RAW fallbacks `9`, and protective abstains `15`.
- `byte_repeat_guard_0_50` versus baseline: harmful irregular routes `13` lower and routed RAW fallbacks `13` lower.
- Newly protected off-target pages under the guard: `browser_Cache_index_txt_0000_fad4a84b8033`, `browser_Cache_index_txt_0001_58ad7a045b9e`, `browser_History_visits_log_0000_77c62981e584`, `browser_History_visits_log_0001_4e3657353908`, `browser_History_visits_log_0002_711f150540ce`, `browser_History_visits_log_0003_3564a90e2e98`, `ide_logs_ide_log_0000_8cded3775d12`, `ide_logs_ide_log_0001_ed2aa904b8d6`.

## What improved and what did not
- The guard kept the checked split-family gain fully intact: worst pool delta vs baseline selector `+0.000x` and vs checked-label split `+0.000x`.
- The guard increased off-target abstain from `0.071` to `0.536` without creating any new checked-page mistakes.
- The guard did not create new abstains that left measurable target-family capacity on the table.
- The remaining off-target failures are mostly structured-family attempts on browser and IDE pages that still resolve to RAW.

## Conservative conclusion
One minimal deterministic guard materially improved off-target protection without harming the checked split-family RAM-relief result. That is useful because it makes the selector safer for live compressed residency using only already-collected features. The remaining problem is broader off-target structured routing, not the repeated-structure irregular false positives that motivated this guard.

**What did we learn that changes the next experiment?**
