# Experiment 20 Report — 2026-03-25

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes. The refreshed split stack is now stronger as a dedicated exact architecture result, not just an implied combination inside the family studies.
2. Progress level: strong narrow progress.
3. What worked in simple words? Using `STRUCTURED_DELTA_V2` for structured pages and `IRREGULAR_LINE_V2` for mixed-irregular pages kept more of the checked pool live in compressed form, and the refreshed guarded split reached `1.619x` on the balanced pool and `1.478x` on churn-heavy mix.
4. What still does not work? The best current split stack still collapses on the harder bursty and mixed-hot-cold patterns, so the architecture is better but not finished.
5. What is the real story so far? The two v2 families now combine into a clearer split exact architecture story. This is a real RAM-relief step because the gain is longer exact compressed residency under updates, not just a smaller stored page.

## Hypothesis
If both family-v2 steps were real format improvements, then a dedicated split-architecture study should show the refreshed split stack materially beating the earlier split stack on the mixed pools.

## Design
- Keep the current guarded selector fixed.
- Reuse the current v2 split routing logic without redesigning it.
- Re-run the checked 128-step update sequences, 128-operation mixed traces, and checked page-pool mixes.
- Compare `RAW`, `STRUCTURED_DELTA_V2`, `IRREGULAR_LINE_V2`, `SPLIT_EXACT_V1`, `SPLIT_EXACT_V2`, the refreshed unguarded split stack, and the refreshed guarded split stack.

## Exact Correctness
- Exact correctness against `RAW`: `held across updates, mixed traces, and pool mixes`.

## Key Pool Results

- `balanced_structured_irregular_pages`: refreshed unguarded split vs `SPLIT_EXACT_V2` `+0.097x`, refreshed guarded split vs guarded baseline `+0.097x`.
- `churn_heavy_mix`: refreshed unguarded split vs `SPLIT_EXACT_V2` `+0.020x`, refreshed guarded split vs guarded baseline `+0.020x`.
- `mostly_structured_pages`: refreshed unguarded split vs `SPLIT_EXACT_V2` `+0.000x`, refreshed guarded split vs guarded baseline `+0.000x`.

## Split Lifetime Change

- `pointer-rich` / `append_hot_region` mixed-trace lifetime: old `128.0`, refreshed `128.0`, earliest promotion old `0`, refreshed `0`.
- `pointer-rich` / `bursty_local_then_scattered` mixed-trace lifetime: old `59.0`, refreshed `59.0`, earliest promotion old `60`, refreshed `60`.
- `pointer-rich` / `mixed_hot_cold` mixed-trace lifetime: old `42.0`, refreshed `42.0`, earliest promotion old `43`, refreshed `43`.
- `pointer-rich` / `pointer_churn_hotset` mixed-trace lifetime: old `128.0`, refreshed `128.0`, earliest promotion old `0`, refreshed `0`.
- `delta-friendly` / `append_hot_region` mixed-trace lifetime: old `128.0`, refreshed `128.0`, earliest promotion old `0`, refreshed `0`.
- `delta-friendly` / `bursty_local_then_scattered` mixed-trace lifetime: old `59.0`, refreshed `59.0`, earliest promotion old `60`, refreshed `60`.
- `delta-friendly` / `mixed_hot_cold` mixed-trace lifetime: old `42.0`, refreshed `42.0`, earliest promotion old `43`, refreshed `43`.
- `delta-friendly` / `pointer_churn_hotset` mixed-trace lifetime: old `128.0`, refreshed `128.0`, earliest promotion old `0`, refreshed `0`.
- `mixed-irregular` / `append_hot_region` mixed-trace lifetime: old `47.0`, refreshed `128.0`, earliest promotion old `48`, refreshed `0`.
- `mixed-irregular` / `bursty_local_then_scattered` mixed-trace lifetime: old `53.0`, refreshed `59.0`, earliest promotion old `54`, refreshed `60`.
- `mixed-irregular` / `mixed_hot_cold` mixed-trace lifetime: old `22.0`, refreshed `42.0`, earliest promotion old `23`, refreshed `43`.
- `mixed-irregular` / `pointer_churn_hotset` mixed-trace lifetime: old `128.0`, refreshed `128.0`, earliest promotion old `0`, refreshed `0`.

## Remaining Collapse Cases

- `pointer-rich / bursty_local_then_scattered -> step 60`.
- `pointer-rich / mixed_hot_cold -> step 43`.
- `delta-friendly / bursty_local_then_scattered -> step 60`.
- `delta-friendly / mixed_hot_cold -> step 43`.
- `mixed-irregular / bursty_local_then_scattered -> step 60`.
- `mixed-irregular / mixed_hot_cold -> step 43`.

## Conservative Conclusion
The selector and the two family implementations stayed fixed, so this is a dedicated architecture readout rather than another format-tuning pass.
The refreshed split stack is a real step toward more usable compressed memory for RAM relief on the checked corpus, but the remaining collapse envelope is still the next blocker.

**What did we learn that changes the next experiment?**
