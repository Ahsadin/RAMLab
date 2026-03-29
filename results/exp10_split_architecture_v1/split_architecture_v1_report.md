# Experiment 10 Report — 2026-03-25

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes. The split wrapper kept more live pages compressed for longer on the mixed pools while staying exact.
2. Progress level: strong narrow progress.
3. What worked in simple words? Routing structured pages to the structured format and irregular pages to the irregular format raised effective capacity to `1.304x` on the balanced pool and `1.408x` on the churn-heavy pool.
4. What still does not work? The wrapper still promotes some pages to RAW on the harder checked patterns, it depends on the existing checked family labels, and it does not yet prove a live runtime selector.
5. What is the real story so far? Two exact page families together now look more believable than either one alone. The split wrapper beats the best single checked family on the mixed pools and ties the structured family on the mostly structured pool (`1.389x`), which is a real step toward RAM relief. But the remaining collapse patterns still mean this is an exact prototype, not a general compressed-RAM replacement.

## Hypothesis
If the structured and irregular exact prototypes are wrapped together as one deterministic split family, then the checked mixed workloads should keep more pages compressed for longer than any single checked family while staying exact.

## Design
- Implement `SPLIT_EXACT_V1` as a real wrapper over the current checked page-family labels only.
- Route `pointer-rich` and `delta-friendly` pages to `STRUCTURED_DELTA_V1`.
- Route `mixed-irregular` pages to `IRREGULAR_LINE_V1`.
- Keep deterministic lookup rules, bounded metadata, and RAW fallback.
- Reuse the checked mixed traces and page-pool mixes.
- Compare directly against `RAW`, `BASE_DELTA`, `FIXED_SIZE_LINE`, `STRUCTURED_DELTA_V1`, and `IRREGULAR_LINE_V1`.
- Reuse the checked Exp5 residency-policy scenarios as comparison context.

## Metrics
- exact correctness against RAW
- mixed-trace operations before RAW promotion
- page-pool effective capacity multiplier
- average useful compressed lifetime per page
- comparison against the best single checked family
- comparison against the checked Exp5 policy scenarios

## Failure modes
- exact correctness fails
- split routing does not beat the best single checked family on mixed pools
- gains show up only as smaller stored size and not as longer live compressed residency
- the wrapper still collapses too quickly to matter for RAM relief

## Exit criteria
- Machine-readable Exp10 outputs exist under `results/exp10_split_architecture_v1/`: met.
- Exact correctness checked against RAW: met.
- Short report recorded in this directory: met.
- Remaining failures recorded clearly: met.

## Observed wins
- `SPLIT_EXACT_V1` stayed exact across the checked mixed traces and page pools.
- On `pointer-rich`, the split wrapper matched the structured family on `pointer_churn_hotset` at `128.0` operations before RAW promotion.
- On `mixed-irregular`, the split wrapper matched the irregular family on `pointer_churn_hotset` at `128.0` operations before RAW promotion.
- `balanced_structured_irregular_pages`: split routing beat the best single checked family (`1.304x` vs `IRREGULAR_LINE_V1` at `1.266x`).
- `churn_heavy_mix`: split routing beat the best single checked family (`1.408x` vs `IRREGULAR_LINE_V1` at `1.311x`).
- `mostly_structured_pages`: split routing tied or trailed the best single checked family (`1.389x` vs `STRUCTURED_DELTA_V1` at `1.389x`).

## Residency-policy scenario comparison
- `balanced_structured_irregular_pages`: split routing reached `1.304x`, `+0.040x` vs `CURRENT_ADAPTIVE`, `+0.047x` vs `PRACTICAL_FAMILY_AWARE`, and `+0.040x` vs the older-family policy oracle.
- `churn_heavy_mix`: split routing reached `1.408x`, `+0.308x` vs `CURRENT_ADAPTIVE`, `+0.312x` vs `PRACTICAL_FAMILY_AWARE`, and `+0.305x` vs the older-family policy oracle.
- `mostly_structured_pages`: split routing reached `1.389x`, `+0.051x` vs `CURRENT_ADAPTIVE`, `+0.062x` vs `PRACTICAL_FAMILY_AWARE`, and `+0.051x` vs the older-family policy oracle.

## Observed regressions or limits
- `delta-friendly` / `append_hot_region` still promotes to RAW by step `48`.
- `delta-friendly` / `bursty_local_then_scattered` still promotes to RAW by step `54`.
- `delta-friendly` / `mixed_hot_cold` still promotes to RAW by step `23`.
- `mixed-irregular` / `append_hot_region` still promotes to RAW by step `48`.
- `mixed-irregular` / `bursty_local_then_scattered` still promotes to RAW by step `54`.
- `mixed-irregular` / `mixed_hot_cold` still promotes to RAW by step `23`.
- `pointer-rich` / `append_hot_region` still promotes to RAW by step `48`.
- `pointer-rich` / `bursty_local_then_scattered` still promotes to RAW by step `54`.
- `pointer-rich` / `mixed_hot_cold` still promotes to RAW by step `23`.
- The split wrapper still depends on the existing checked family labels. It does not solve live classification yet.
- This is still a software representational study with checked traces, not proof that arbitrary software can execute from compressed RAM.

## Final synthesis
- The split direction survives contact with a real wrapper, not just a report-only routing shortcut.
- The mixed-pool gains now come from exact live compressed residency under reads and updates, which is directly aligned with RAM-relief usefulness.
- One unified exact family now looks less plausible than a small exact family set with deterministic routing.
- The next missing piece is not another page format. It is a controller-level study of how a real system would choose and maintain these families.

## What remains unverified
- The routing cost and metadata cost of a live controller path are still unmeasured.
- The current split wrapper uses checked labels, not a deployable runtime classifier.
- The checked traces are still deterministic and narrow compared with live arbitrary workloads.

**What did we learn that changes the next experiment?**