# Experiment 11 Report — 2026-03-25

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes. It shows the split-family gain survives when expressed as a controller-style maintenance policy, not only as a wrapper benchmark.
2. Progress level: partial progress.
3. What worked in simple words? The new policy stayed exact, matched the static split result, and still reached `1.304x` on the balanced pool and `1.408x` on the churn-heavy pool.
4. What still does not work? The controller policy did not beat the static split wrapper, it still depends on checked family labels, and the same hard mutation patterns still fall back to RAW.
5. What is the real story so far? The split-family direction now looks stable enough to survive translation from a static wrapper into the workload policy framework. That is useful evidence for RAM-relief relevance, but controller logic alone does not add extra residency. The remaining bottleneck is still the page-format failure envelope and the lack of a live selector.

## Hypothesis
If the checked structured and irregular exact families are routed once by a bounded controller policy and then maintained only within that family, the mixed page pools should keep the Exp10 split gains without losing exactness.

## Design
- Add one residency policy: `SPLIT_MAINTENANCE_V1`.
- Route `pointer-rich` and `delta-friendly` pages to `STRUCTURED_DELTA_V1` at start.
- Route `mixed-irregular` pages to `IRREGULAR_LINE_V1` at start.
- Allow only in-family adaptive recompress through the routed page format.
- Promote to `RAW` when that routed family can no longer hold the page.
- Do not switch families and do not invent a new classifier.
- Compare directly against `CURRENT_ADAPTIVE`, `PRACTICAL_FAMILY_AWARE`, `ORACLE_UPPER_BOUND`, and static `SPLIT_EXACT_V1`.

## Metrics
- exact read and write correctness
- effective capacity multiplier
- average useful compressed lifetime per page
- cumulative bytes touched proxy
- cumulative write amplification proxy
- recompress count
- RAW promotion count

## Failure modes
- the policy loses exactness
- the policy falls behind the static split wrapper
- the policy only lowers cost counters without improving live compressed residency
- the same hard update patterns still collapse too quickly for RAM relief to matter

## Exit criteria
- Machine-readable Exp11 outputs exist under `results/exp11_split_policy_v1/`: met.
- Exact correctness checked against RAW: met.
- Short report recorded in this directory: met.

## Observed wins
- `balanced_structured_irregular_pages`: split policy reached `1.304x`, `+0.040x` vs `CURRENT_ADAPTIVE`, `+0.047x` vs `PRACTICAL_FAMILY_AWARE`, and `+0.040x` vs the older-family oracle.
- `churn_heavy_mix`: split policy reached `1.408x`, `+0.308x` vs `CURRENT_ADAPTIVE`, `+0.312x` vs `PRACTICAL_FAMILY_AWARE`, and `+0.305x` vs the older-family oracle.
- `mostly_structured_pages`: split policy reached `1.389x`, `+0.051x` vs `CURRENT_ADAPTIVE`, `+0.062x` vs `PRACTICAL_FAMILY_AWARE`, and `+0.051x` vs the older-family oracle.
- `SPLIT_MAINTENANCE_V1` matched the static `SPLIT_EXACT_V1` wrapper on effective capacity in every checked pool.

## Cost comparison vs static split
- `balanced_structured_irregular_pages`: split policy bytes touched delta vs static split was `+0` and write amplification delta was `+0`.
- `churn_heavy_mix`: split policy bytes touched delta vs static split was `+0` and write amplification delta was `+0`.
- `mostly_structured_pages`: split policy bytes touched delta vs static split was `+0` and write amplification delta was `+0`.

## Observed regressions or limits
- `balanced_structured_irregular_pages`: controller maintenance did not beat the static split wrapper (`1.304x` vs `1.304x`).
- `churn_heavy_mix`: controller maintenance did not beat the static split wrapper (`1.408x` vs `1.408x`).
- `mostly_structured_pages`: controller maintenance did not beat the static split wrapper (`1.389x` vs `1.389x`).
- `pointer-rich` / `append_hot_region` still falls back to RAW by step `48` under the routed split path.
- `pointer-rich` / `bursty_local_then_scattered` still falls back to RAW by step `54` under the routed split path.
- `delta-friendly` / `append_hot_region` still falls back to RAW by step `48` under the routed split path.
- `delta-friendly` / `bursty_local_then_scattered` still falls back to RAW by step `54` under the routed split path.
- `mixed-irregular` / `append_hot_region` still falls back to RAW by step `48` under the routed split path.
- `mixed-irregular` / `bursty_local_then_scattered` still falls back to RAW by step `54` under the routed split path.
- `pointer-rich` / `mixed_hot_cold` still falls back to RAW by step `23` under the routed split path.
- `delta-friendly` / `mixed_hot_cold` still falls back to RAW by step `23` under the routed split path.
- `mixed-irregular` / `mixed_hot_cold` still falls back to RAW by step `23` under the routed split path.
- The policy still depends on the checked family labels. It does not solve live selection yet.
- This study still uses checked traces and software proxies, not a live memory controller.

## Final synthesis
- The split-family benefit survives inside the controller-style policy framework instead of disappearing outside the static wrapper benchmark.
- The policy does not add new residency beyond the routed page formats themselves, so the next bottleneck is still format robustness and live family selection.
- This is still a real RAM-relief step because it strengthens confidence that the split exact architecture is about live compressed residency, not a one-off measurement artifact.

## What remains unverified
- A live selector that does not rely on checked labels is still missing.
- Controller metadata and retagging costs are still only modeled indirectly.
- The remaining collapse patterns still limit how often pages can stay compressed as live memory.

**What did we learn that changes the next experiment?**
