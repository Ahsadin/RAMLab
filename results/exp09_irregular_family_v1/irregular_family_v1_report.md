# Experiment 9 Report — 2026-03-24

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes. The irregular exact family kept the checked irregular pages compressed for longer while staying exact, and the split family was stronger than any single checked family on the mixed pools.
2. Progress level: strong narrow progress.
3. What worked in simple words? One bounded spill/slack line let the irregular pages survive many more live-style updates, and the split family reached `1.304x` capacity on the balanced pool and `1.408x` on the churn-heavy pool.
4. What still does not work? Some checked traces still collapse to RAW, the irregular family is still not the best structured-page choice, and this still relies on checked family labels rather than a live runtime selector.
5. What is the real story so far? A small exact family set now looks more plausible than one unified exact page format. The irregular family fixes a real blind spot in the mixed workloads, the split family is stronger on mixed pools, and it still ties the structured family on the mostly structured pool at `1.389x`. That is real progress toward RAM relief because the gain is longer exact compressed residency under updates, not just a smaller stored page.

## Prototype bounds
- one fixed line slot size per page
- one optional spill/slack line bounded at `+24` bytes
- one spill line may store a widened encoded payload or one raw 64-byte line
- deterministic lookup by line index
- RAW fallback if a second spill line would be needed

## Where IRREGULAR_LINE_V1 improved over FIXED_SIZE_LINE
- `append_hot_region` updates: compressed lifetime improved from `39.0` to `47.0`.
- `bursty_local_then_scattered` updates: compressed lifetime improved from `35.0` to `41.0`.
- `mixed_hot_cold` updates: compressed lifetime improved from `18.0` to `22.0`.
- `pointer_churn_hotset` updates: compressed lifetime improved from `19.0` to `128.0`.
- `append_hot_region` mixed traces: compressed residency improved from `39.0` to `47.0` operations.
- `bursty_local_then_scattered` mixed traces: compressed residency improved from `47.0` to `53.0` operations.
- `mixed_hot_cold` mixed traces: compressed residency improved from `18.0` to `22.0` operations.
- `pointer_churn_hotset` mixed traces: compressed residency improved from `19.0` to `128.0` operations.

## Page-pool summary
| Pool | Target | Exact | Capacity | Avg lifetime | Support |
| --- | --- | --- | --- | --- | --- |
| balanced_structured_irregular_pages | BASE_DELTA | 1 | 1.202x | 28.667 | weakly |
| balanced_structured_irregular_pages | FIXED_SIZE_LINE | 1 | 1.236x | 43.0 | strongly |
| balanced_structured_irregular_pages | IRREGULAR_LINE_V1 | 1 | 1.266x | 50.0 | strongly |
| balanced_structured_irregular_pages | RAW | 1 | 1.0x | 0.0 | not_at_all |
| balanced_structured_irregular_pages | SPLIT_FAMILY_V1 | 1 | 1.304x | 50.0 | strongly |
| balanced_structured_irregular_pages | STRUCTURED_DELTA_V1 | 1 | 1.229x | 33.333 | strongly |
| churn_heavy_mix | BASE_DELTA | 1 | 1.079x | 12.333 | not_at_all |
| churn_heavy_mix | FIXED_SIZE_LINE | 1 | 1.091x | 18.5 | weakly |
| churn_heavy_mix | IRREGULAR_LINE_V1 | 1 | 1.311x | 75.0 | strongly |
| churn_heavy_mix | RAW | 1 | 1.0x | 0.0 | not_at_all |
| churn_heavy_mix | SPLIT_FAMILY_V1 | 1 | 1.408x | 75.0 | strongly |
| churn_heavy_mix | STRUCTURED_DELTA_V1 | 1 | 1.283x | 50.0 | strongly |
| mostly_structured_pages | BASE_DELTA | 1 | 1.338x | 43.0 | strongly |
| mostly_structured_pages | FIXED_SIZE_LINE | 1 | 1.293x | 43.0 | strongly |
| mostly_structured_pages | IRREGULAR_LINE_V1 | 1 | 1.326x | 50.0 | strongly |
| mostly_structured_pages | RAW | 1 | 1.0x | 0.0 | not_at_all |
| mostly_structured_pages | SPLIT_FAMILY_V1 | 1 | 1.389x | 50.0 | strongly |
| mostly_structured_pages | STRUCTURED_DELTA_V1 | 1 | 1.389x | 50.0 | strongly |

## Split-family verdict
- `balanced_structured_irregular_pages`: split family is stronger than any single checked family here (`1.304x` vs `IRREGULAR_LINE_V1` at `1.266x`).
- `churn_heavy_mix`: split family is stronger than any single checked family here (`1.408x` vs `IRREGULAR_LINE_V1` at `1.311x`).
- `mostly_structured_pages`: split family did not beat the best single checked family (`1.389x` vs `STRUCTURED_DELTA_V1` at `1.389x`).

## Remaining failures
- `append_hot_region` still promotes to RAW by step `48`.
- `bursty_local_then_scattered` still promotes to RAW by step `54`.
- `mixed_hot_cold` still promotes to RAW by step `23`.

## What remains unverified
- The controller-level cost of these lookup and update rules is still unmeasured.
- The checked traces are deterministic and narrow, not live arbitrary application execution.
- The split result here still uses checked family labels rather than a deployable runtime selector.

**What did we learn that changes the next experiment?**