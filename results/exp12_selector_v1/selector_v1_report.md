# Experiment 12 Report — 2026-03-25

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes. The split-family gain no longer depends on checked family labels on this corpus; a simple deterministic selector recovered it from page features alone.
2. Progress level: strong narrow progress.
3. What worked in simple words? The selector matched the checked family labels on all checked pages and kept the same `1.304x` balanced-pool capacity and `1.408x` churn-heavy capacity as the checked-label split baselines.
4. What still does not work? This selector is only checked on six fixture pages, it still inherits the same hard RAW-fallback patterns, and it does not prove the rule will hold on broader pages.
5. What is the real story so far? The program now has a first checked-label-free routing path that keeps the split-family RAM-relief result on the current corpus. That is useful because it removes one modeling crutch. But the evidence is still narrow: the corpus is tiny, the selector never had to abstain, and the underlying page-format collapse points still remain.

## Hypothesis
If a simple deterministic selector can recover the checked split-family routing from existing page features alone, then the split-family gain should survive without using checked family labels as selector input.

## Design
- Reuse the existing checked page-summary features only: `pointer_density_estimate`, `word_delta_score`, `entropy`, and `zero_fraction`.
- Keep taxonomy unchanged and use the checked family labels only as evaluation ground truth.
- Route selector outputs to `STRUCTURED_DELTA_V1`, `IRREGULAR_LINE_V1`, or abstain to `RAW`.
- Reuse the checked page-pool mixes from Experiment 5.
- Compare directly against checked-label `SPLIT_EXACT_V1`, `SPLIT_MAINTENANCE_V1`, `CURRENT_ADAPTIVE`, and `PRACTICAL_FAMILY_AWARE`.

## Metrics
- selector agreement against checked family labels
- selector mistake breakdown
- abstain rate and abstain help/hurt counts
- exact correctness on the checked pools
- effective capacity multiplier
- average useful compressed lifetime per page
- cumulative bytes touched proxy
- cumulative write amplification proxy

## Failure modes
- selector agreement collapses without checked labels
- abstain-to-RAW fires often enough to erase the split-family gain
- selector-routed split falls behind the checked-label split baselines
- the same hard mutation patterns still dominate even with correct routing

## Exit criteria
- Machine-readable Exp12 outputs exist under `results/exp12_selector_v1/`: met.
- Exact correctness checked against RAW: met.
- Short report recorded in this directory: met.

## Selector agreement
- `delta-friendly`: selector agreement was `1.000` with abstain fraction `0.000`.
- `mixed-irregular`: selector agreement was `1.000` with abstain fraction `0.000`.
- `pointer-rich`: selector agreement was `1.000` with abstain fraction `0.000`.
- Overall abstain rate was `0.000` with `0` helpful abstains and `0` harmful abstains.

## Pool comparison
- `balanced_structured_irregular_pages`: selector split reached `1.304x`, `+0.000x` vs checked-label `SPLIT_EXACT_V1`, `+0.000x` vs `SPLIT_MAINTENANCE_V1`, `+0.040x` vs `CURRENT_ADAPTIVE`, and `+0.047x` vs `PRACTICAL_FAMILY_AWARE`.
- `balanced_structured_irregular_pages`: selector bytes touched delta vs checked-label split was `+0` and write amplification delta was `+0`.
- `churn_heavy_mix`: selector split reached `1.408x`, `+0.000x` vs checked-label `SPLIT_EXACT_V1`, `+0.000x` vs `SPLIT_MAINTENANCE_V1`, `+0.308x` vs `CURRENT_ADAPTIVE`, and `+0.312x` vs `PRACTICAL_FAMILY_AWARE`.
- `churn_heavy_mix`: selector bytes touched delta vs checked-label split was `+0` and write amplification delta was `+0`.
- `mostly_structured_pages`: selector split reached `1.389x`, `+0.000x` vs checked-label `SPLIT_EXACT_V1`, `+0.000x` vs `SPLIT_MAINTENANCE_V1`, `+0.051x` vs `CURRENT_ADAPTIVE`, and `+0.062x` vs `PRACTICAL_FAMILY_AWARE`.
- `mostly_structured_pages`: selector bytes touched delta vs checked-label split was `+0` and write amplification delta was `+0`.

## Observed regressions or limits
- The selector never used RAW abstain on the checked corpus, so this experiment did not exercise a real abstain help/hurt tradeoff.
- `delta-friendly` / `append_hot_region` still falls back to RAW by step `48`.
- `delta-friendly` / `bursty_local_then_scattered` still falls back to RAW by step `54`.
- `delta-friendly` / `mixed_hot_cold` still falls back to RAW by step `23`.
- `mixed-irregular` / `append_hot_region` still falls back to RAW by step `48`.
- `mixed-irregular` / `bursty_local_then_scattered` still falls back to RAW by step `54`.
- `mixed-irregular` / `mixed_hot_cold` still falls back to RAW by step `23`.
- `pointer-rich` / `append_hot_region` still falls back to RAW by step `48`.
- `pointer-rich` / `bursty_local_then_scattered` still falls back to RAW by step `54`.
- `pointer-rich` / `mixed_hot_cold` still falls back to RAW by step `23`.
- The checked selector corpus is only six pages, so perfect agreement here is narrow evidence.
- The selector uses only static checked features and still is not a live hardware-ready classifier.

## Final synthesis
- The checked-label-free selector kept the split-family gain on the current corpus, which is a real step toward usable compressed memory because routing no longer depends on oracle labels.
- The selector did not improve beyond the checked-label split baselines; it only recovered them.
- The next bottleneck is broader selector validation and the remaining format-level collapse envelope, not another routing rule tweak.

## What remains unverified
- Whether these simple rules still separate the families outside the tiny checked corpus.
- Whether a useful abstain-to-RAW policy appears once the selector sees less separable pages.
- Whether the same gain survives when the selector is fed noisier or broader page populations.

**What did we learn that changes the next experiment?**
