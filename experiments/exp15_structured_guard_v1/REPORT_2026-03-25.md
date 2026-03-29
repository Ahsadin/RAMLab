# Experiment 15 Report — 2026-03-25

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes. The split selector no longer wastes routes on the remaining repeated delta-like browser and IDE pages, while keeping the checked RAM-relief result unchanged.
2. Progress level: strong narrow progress.
3. What worked in simple words? Adding the same `byte_repeat_fraction <= 0.5` guard to the `delta-friendly` route kept the checked pools flat and removed the last `9` off-target routed `RAW` fallbacks that remained after Exp14.
4. What still does not work? This is still a tiny checked corpus, the selector now abstains on most off-target pages instead of proving broad routing skill, and the old format-level collapse points are unchanged.
5. What is the real story so far? The split selector now has simple repeat guards on both the irregular and delta routes, and on this corpus that is enough to keep only the truly useful structured pages compressed while abstaining on the broader browser and IDE pages. That is a real step toward usable compressed memory because it removes wasteful live-routing attempts, but it is still narrow evidence rather than a deployable global selector.

## Hypothesis
If the remaining off-target structured failures are repeated delta-like pages, then one bounded `byte_repeat_fraction` guard on the `delta-friendly` route should remove those failures without hurting the checked structured pages.

## Design
- Keep the Exp14 irregular `byte_repeat_fraction <= 0.5` guard fixed.
- Add one new bounded guard only to the `delta-friendly` route: `byte_repeat_fraction <= 0.5`.
- Reuse already-collected page-summary features only.
- Compare against baseline `SELECTOR_SPLIT_V1`, Exp14 `byte_repeat_guard_0_50`, and checked-label `SPLIT_EXACT_V1`.
- Measure checked-page behavior on the six split-family reference pages and off-target behavior on the broader browser and IDE pages.

## Metrics
- checked-page selector agreement
- checked pool effective capacity multiplier
- checked average useful compressed lifetime per page
- off-target abstain rate
- routed RAW fallbacks
- delta-route RAW fallbacks
- protective abstains versus abstains that leave capacity on the table

## Failure modes
- the delta-route guard harms checked delta-friendly coverage
- checked pool RAM relief drops against the Exp14 guard or checked-label split
- off-target routed RAW fallbacks remain high
- the new abstains leave measurable capacity on the table

## Exit criteria
- Machine-readable Exp15 outputs exist under `results/exp15_structured_guard_v1/`: met.
- Negative results remain visible: met.

## Checked-page comparison
- `baseline`: checked agreement `1.000`, balanced capacity `1.304x`, churn-heavy capacity `1.408x`, minimum useful lifetime `50.0` operations, and worst pool delta vs checked-label split `+0.000x`.
- `byte_repeat_guard_0_50`: checked agreement `1.000`, balanced capacity `1.304x`, churn-heavy capacity `1.408x`, minimum useful lifetime `50.0` operations, and worst pool delta vs checked-label split `+0.000x`.
- `delta_route_repeat_guard_0_50`: checked agreement `1.000`, balanced capacity `1.304x`, churn-heavy capacity `1.408x`, minimum useful lifetime `50.0` operations, and worst pool delta vs checked-label split `+0.000x`.

## Off-target routing comparison
- `baseline`: off-target abstain `0.071`, routed RAW fallbacks `22`, delta-route RAW fallbacks `9`, and routed compressed pages `4`.
- `byte_repeat_guard_0_50`: off-target abstain `0.536`, routed RAW fallbacks `9`, delta-route RAW fallbacks `9`, and routed compressed pages `4`.
- `delta_route_repeat_guard_0_50`: off-target abstain `0.857`, routed RAW fallbacks `0`, delta-route RAW fallbacks `0`, and routed compressed pages `4`.
- `delta_route_repeat_guard_0_50` versus Exp14: routed RAW fallbacks `9` lower and delta-route RAW fallbacks `9` lower.
- Newly protected off-target pages under the structured guard: `browser_History_visits_log_0004_580af841a18a`, `browser_Sessions_sessionstore_json_0000_a79925bd6fef`, `ide_src_app_py_0000_27cf24b57076`, `ide_src_template_html_0000_67185a69cb94`, `browser_IndexedDB_zero_state_bin_0000_dbfa51563519`, `browser_IndexedDB_zero_state_bin_0001_d1dacc4e491c`, `browser_Preferences_json_0000_abf5da768518`, `ide__vscode_settings_json_0000_6901ec16aff0`, `ide_workspaceStorage_state_json_0000_d3fb15166663`.

## What improved and what did not
- The Exp15 guard kept the checked split-family gain fully intact: worst pool delta vs Exp14 `+0.000x` and vs checked-label split `+0.000x`.
- The Exp15 guard raised off-target abstain from `0.536` to `0.857` and reduced routed RAW fallbacks from `9` to `0`.
- The Exp15 guard did not create new abstains that left measurable target-family capacity on the table.
- The format-level collapse points remain unchanged: `append_hot_region`, `bursty_local_then_scattered`, and `mixed_hot_cold` still fail on the same earlier timeline.

## Conservative conclusion
One additional bounded structured-route guard removed the last remaining off-target routed RAW fallbacks without harming the checked split-family RAM-relief result. That is useful because the selector now wastes fewer live-routing attempts. The next bottleneck is no longer these repeated off-target routes; it is broader validation and the unchanged format-level collapse envelope.

**What did we learn that changes the next experiment?**
