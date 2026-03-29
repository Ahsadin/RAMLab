# Experiment 13 Report — 2026-03-25

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes. It shows how much selector threshold movement the current split-family result can tolerate before live compressed residency starts to break.
2. Progress level: strong narrow progress.
3. What worked in simple words? Some bounded threshold changes kept the full checked split-family gain, and the best full-gain variant `irregular_delta_max_0_05` still held `1.304x` on the balanced pool and `1.408x` on the churn-heavy pool.
4. What still does not work? Useful abstain is still weak. The browser pages mostly need abstain because routed formats just fall back to RAW, but the stricter thresholds that create that abstain region also start breaking the checked mixed-irregular pages.
5. What is the real story so far? The selector has some narrow margin, but not a wide one. The checked split-family gain survives small threshold moves, yet the stronger abstain frontier `irregular_entropy_min_4_50` only appears by giving up checked coverage. That means the current feature set is enough for a first selector, but not yet enough for a robust broad selector.

## Hypothesis
If the current checked-label-free selector has real robustness margin, then bounded threshold changes should preserve the checked split-family gains while creating a useful abstain region on the broader browser and IDE pages.

## Design
- Reuse the same selector feature set from Experiment 12: `pointer_density_estimate`, `word_delta_score`, `entropy`, and `zero_fraction`.
- Sweep bounded threshold variants around the current rule set, plus one stricter abstain-frontier stress point.
- Keep the six checked split-family pages as the in-scope reference set.
- Use the broader browser and IDE pages as off-target pages to make abstain behavior real.
- Compare checked-page pool behavior against checked-label `SPLIT_EXACT_V1`, `SPLIT_MAINTENANCE_V1`, `CURRENT_ADAPTIVE`, and `PRACTICAL_FAMILY_AWARE`.

## Metrics
- selector agreement against checked family labels
- mistake breakdown on the six checked pages
- effective capacity multiplier on the checked pools
- average useful compressed lifetime per page
- off-target abstain rate
- newly routed and newly abstained off-target pages
- protective abstains versus abstains that leave capacity on the table

## Failure modes
- checked split-family gains disappear under small threshold moves
- abstain becomes real only after the checked pages start failing
- stricter routing just trades one wrong route for another without clear protection
- broader validation still looks unjustified after the sweep

## Exit criteria
- Machine-readable Exp13 outputs exist under `results/exp13_selector_frontier/`: met.
- Short report recorded in this directory: met.
- Negative results remain visible: met.

## Checked-page frontier
- `baseline` (pointer `0.5`, delta `0.8`, irregular entropy `3.5`, irregular delta `0.1`, irregular pointer `0.125`, irregular zero `0.6`): checked agreement `1.000`, worst pool delta vs checked-label split `+0.000x`, off-target abstain fraction `0.071`.
- `pointer_min_0_35` (pointer `0.35`, delta `0.8`, irregular entropy `3.5`, irregular delta `0.1`, irregular pointer `0.125`, irregular zero `0.6`): checked agreement `1.000`, worst pool delta vs checked-label split `+0.000x`, off-target abstain fraction `0.071`.
- `pointer_min_0_65` (pointer `0.65`, delta `0.8`, irregular entropy `3.5`, irregular delta `0.1`, irregular pointer `0.125`, irregular zero `0.6`): checked agreement `1.000`, worst pool delta vs checked-label split `+0.000x`, off-target abstain fraction `0.071`.
- `delta_min_0_70` (pointer `0.5`, delta `0.7`, irregular entropy `3.5`, irregular delta `0.1`, irregular pointer `0.125`, irregular zero `0.6`): checked agreement `1.000`, worst pool delta vs checked-label split `+0.000x`, off-target abstain fraction `0.071`.
- `delta_min_0_90` (pointer `0.5`, delta `0.9`, irregular entropy `3.5`, irregular delta `0.1`, irregular pointer `0.125`, irregular zero `0.6`): checked agreement `1.000`, worst pool delta vs checked-label split `+0.000x`, off-target abstain fraction `0.107`.
- `irregular_entropy_min_3_20` (pointer `0.5`, delta `0.8`, irregular entropy `3.2`, irregular delta `0.1`, irregular pointer `0.125`, irregular zero `0.6`): checked agreement `1.000`, worst pool delta vs checked-label split `+0.000x`, off-target abstain fraction `0.071`.
- `irregular_entropy_min_3_80` (pointer `0.5`, delta `0.8`, irregular entropy `3.8`, irregular delta `0.1`, irregular pointer `0.125`, irregular zero `0.6`): checked agreement `0.833`, worst pool delta vs checked-label split `-0.107x`, off-target abstain fraction `0.071`.
- `irregular_entropy_min_4_50` (pointer `0.5`, delta `0.8`, irregular entropy `4.5`, irregular delta `0.1`, irregular pointer `0.125`, irregular zero `0.6`): checked agreement `0.667`, worst pool delta vs checked-label split `-0.125x`, off-target abstain fraction `0.214`.
- `irregular_delta_max_0_05` (pointer `0.5`, delta `0.8`, irregular entropy `3.5`, irregular delta `0.05`, irregular pointer `0.125`, irregular zero `0.6`): checked agreement `1.000`, worst pool delta vs checked-label split `+0.000x`, off-target abstain fraction `0.107`.
- `irregular_delta_max_0_20` (pointer `0.5`, delta `0.8`, irregular entropy `3.5`, irregular delta `0.2`, irregular pointer `0.125`, irregular zero `0.6`): checked agreement `1.000`, worst pool delta vs checked-label split `+0.000x`, off-target abstain fraction `0.071`.
- `irregular_pointer_max_0_08` (pointer `0.5`, delta `0.8`, irregular entropy `3.5`, irregular delta `0.1`, irregular pointer `0.08`, irregular zero `0.6`): checked agreement `0.833`, worst pool delta vs checked-label split `-0.041x`, off-target abstain fraction `0.071`.
- `irregular_pointer_max_0_20` (pointer `0.5`, delta `0.8`, irregular entropy `3.5`, irregular delta `0.1`, irregular pointer `0.2`, irregular zero `0.6`): checked agreement `1.000`, worst pool delta vs checked-label split `+0.000x`, off-target abstain fraction `0.071`.
- `irregular_zero_max_0_50` (pointer `0.5`, delta `0.8`, irregular entropy `3.5`, irregular delta `0.1`, irregular pointer `0.125`, irregular zero `0.5`): checked agreement `0.833`, worst pool delta vs checked-label split `-0.107x`, off-target abstain fraction `0.071`.
- `irregular_zero_max_0_70` (pointer `0.5`, delta `0.8`, irregular entropy `3.5`, irregular delta `0.1`, irregular pointer `0.125`, irregular zero `0.7`): checked agreement `1.000`, worst pool delta vs checked-label split `+0.000x`, off-target abstain fraction `0.071`.

## Off-target abstain behavior
- `baseline`: off-target abstain `0.071` with `2` protective abstains, `0` abstains that leave capacity on the table, `0` newly abstained pages, and `22` routed RAW fallbacks.
- `pointer_min_0_35`: off-target abstain `0.071` with `2` protective abstains, `0` abstains that leave capacity on the table, `0` newly abstained pages, and `22` routed RAW fallbacks.
- `pointer_min_0_65`: off-target abstain `0.071` with `2` protective abstains, `0` abstains that leave capacity on the table, `0` newly abstained pages, and `22` routed RAW fallbacks.
- `delta_min_0_70`: off-target abstain `0.071` with `2` protective abstains, `0` abstains that leave capacity on the table, `0` newly abstained pages, and `22` routed RAW fallbacks.
- `delta_min_0_90`: off-target abstain `0.107` with `3` protective abstains, `0` abstains that leave capacity on the table, `1` newly abstained pages, and `21` routed RAW fallbacks.
- `irregular_entropy_min_3_20`: off-target abstain `0.071` with `2` protective abstains, `0` abstains that leave capacity on the table, `0` newly abstained pages, and `22` routed RAW fallbacks.
- `irregular_entropy_min_3_80`: off-target abstain `0.071` with `2` protective abstains, `0` abstains that leave capacity on the table, `0` newly abstained pages, and `22` routed RAW fallbacks.
- `irregular_entropy_min_4_50`: off-target abstain `0.214` with `6` protective abstains, `0` abstains that leave capacity on the table, `4` newly abstained pages, and `18` routed RAW fallbacks.
- `irregular_delta_max_0_05`: off-target abstain `0.107` with `3` protective abstains, `0` abstains that leave capacity on the table, `1` newly abstained pages, and `21` routed RAW fallbacks.
- `irregular_delta_max_0_20`: off-target abstain `0.071` with `2` protective abstains, `0` abstains that leave capacity on the table, `0` newly abstained pages, and `22` routed RAW fallbacks.
- `irregular_pointer_max_0_08`: off-target abstain `0.071` with `2` protective abstains, `0` abstains that leave capacity on the table, `0` newly abstained pages, and `22` routed RAW fallbacks.
- `irregular_pointer_max_0_20`: off-target abstain `0.071` with `2` protective abstains, `0` abstains that leave capacity on the table, `0` newly abstained pages, and `22` routed RAW fallbacks.
- `irregular_zero_max_0_50`: off-target abstain `0.071` with `2` protective abstains, `0` abstains that leave capacity on the table, `0` newly abstained pages, and `22` routed RAW fallbacks.
- `irregular_zero_max_0_70`: off-target abstain `0.071` with `2` protective abstains, `0` abstains that leave capacity on the table, `0` newly abstained pages, and `22` routed RAW fallbacks.

## Essential versus loose thresholds
- Loose enough on the checked set: `pointer_min_0_35` kept the full split gain and changed off-target abstain by `+0.000`.
- Loose enough on the checked set: `pointer_min_0_65` kept the full split gain and changed off-target abstain by `+0.000`.
- Loose enough on the checked set: `delta_min_0_70` kept the full split gain and changed off-target abstain by `+0.000`.
- Loose enough on the checked set: `delta_min_0_90` kept the full split gain and changed off-target abstain by `+0.036`.
- Loose enough on the checked set: `irregular_entropy_min_3_20` kept the full split gain and changed off-target abstain by `+0.000`.
- Loose enough on the checked set: `irregular_delta_max_0_05` kept the full split gain and changed off-target abstain by `+0.036`.
- Loose enough on the checked set: `irregular_delta_max_0_20` kept the full split gain and changed off-target abstain by `+0.000`.
- Loose enough on the checked set: `irregular_pointer_max_0_20` kept the full split gain and changed off-target abstain by `+0.000`.
- Loose enough on the checked set: `irregular_zero_max_0_70` kept the full split gain and changed off-target abstain by `+0.000`.
- Essential or tight boundary: `irregular_entropy_min_3_80` dropped checked agreement to `0.833` or reduced pool capacity by `0.107x`.
- Essential or tight boundary: `irregular_entropy_min_4_50` dropped checked agreement to `0.667` or reduced pool capacity by `0.125x`.
- Essential or tight boundary: `irregular_pointer_max_0_08` dropped checked agreement to `0.833` or reduced pool capacity by `0.041x`.
- Essential or tight boundary: `irregular_zero_max_0_50` dropped checked agreement to `0.833` or reduced pool capacity by `0.107x`.

## Where abstain helps or hurts
- Best full-gain abstain variant `irregular_delta_max_0_05` newly abstained 1 off-target pages while keeping the checked split gain: `ide_logs_ide_log_0002_6cc9bdc6e5a7`.
- Strict frontier `irregular_entropy_min_4_50` created the strongest abstain region, but only by newly abstaining pages such as `browser_Cache_cache_block_bin_0000_6fd15e3d4a96`, `browser_Cache_cache_block_bin_0001_d2834b0aadd4`, `browser_Cache_cache_block_bin_0002_8e751240cd7a`, `browser_Cache_cache_block_bin_0003_271479094560` while losing checked coverage.

## Conservative conclusion
The selector has some real robustness margin, but the useful abstain frontier is still narrow. Small threshold moves can trim a few off-target routes without hurting the checked split-family result, yet the broader protective abstain region only appears once checked mixed-irregular coverage starts to fail.

**What did we learn that changes the next experiment?**
