# Experiment 18 Report — 2026-03-25

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes. The structured-family v2 change extends live compressed lifetime on the checked structured pages without touching selector rules.
2. Progress level: strong narrow progress.
3. What worked in simple words? Allowing one extra bounded wide local delta slot kept more structured pages compressed for longer, and the guarded split using v2 reached `1.522x` on the balanced pool and `1.458x` on the churn-heavy pool.
4. What still does not work? This does not change the irregular family, and any structured patterns still listed below still need another format step.
5. What is the real story so far? Exp17 said the structured side mainly needed one more bounded wide local pressure release. Exp18 tests that directly. The result shows whether that exact bounded change is enough to materially extend usable compressed residency before we redesign anything larger.

## Hypothesis
If the remaining structured collapses mainly need one more bounded wide local delta slot, then `STRUCTURED_DELTA_V2` should extend structured compressed lifetime and improve the split stacks that route into the structured family.

## Design
- Keep the current guarded selector fixed.
- Implement `STRUCTURED_DELTA_V2` with the same one absolute exception as v1 and one additional bounded wide local delta slot.
- Reuse the checked 128-step update sequences, 128-operation mixed traces, and checked page-pool mixes.
- Compare against `RAW`, `STRUCTURED_DELTA_V1`, `IRREGULAR_LINE_V1`, `SPLIT_EXACT_V1`, and guarded selector split baselines.

## Exact Correctness
- Exact correctness against `RAW`: `held across updates, mixed traces, and pool mixes`.

## Key Pool Results

- `balanced_structured_irregular_pages`: `STRUCTURED_DELTA_V2` vs v1 `+0.195x`, `SPLIT_EXACT_V2` vs v1 `+0.221x`, guarded split v2 vs v1 `+0.221x`.
- `churn_heavy_mix`: `STRUCTURED_DELTA_V2` vs v1 `+0.044x`, `SPLIT_EXACT_V2` vs v1 `+0.052x`, guarded split v2 vs v1 `+0.052x`.
- `mostly_structured_pages`: `STRUCTURED_DELTA_V2` vs v1 `+0.419x`, `SPLIT_EXACT_V2` vs v1 `+0.419x`, guarded split v2 vs v1 `+0.419x`.

## Structured Collapse Envelope

- Collapse disappeared under `STRUCTURED_DELTA_V2`: `pointer-rich / append_hot_region`.
- Collapse disappeared under `STRUCTURED_DELTA_V2`: `delta-friendly / append_hot_region`.
- Remaining structured collapse under `STRUCTURED_DELTA_V2`: `pointer-rich / bursty_local_then_scattered -> step 60`.
- Remaining structured collapse under `STRUCTURED_DELTA_V2`: `pointer-rich / mixed_hot_cold -> step 43`.
- Remaining structured collapse under `STRUCTURED_DELTA_V2`: `delta-friendly / bursty_local_then_scattered -> step 60`.
- Remaining structured collapse under `STRUCTURED_DELTA_V2`: `delta-friendly / mixed_hot_cold -> step 43`.

## Structured Lifetime Change

- `pointer-rich` / `append_hot_region` mixed-trace lifetime: v1 `47.0`, v2 `128.0`, earliest promotion v1 `48`, v2 `0`.
- `pointer-rich` / `bursty_local_then_scattered` mixed-trace lifetime: v1 `53.0`, v2 `59.0`, earliest promotion v1 `54`, v2 `60`.
- `pointer-rich` / `mixed_hot_cold` mixed-trace lifetime: v1 `22.0`, v2 `42.0`, earliest promotion v1 `23`, v2 `43`.
- `pointer-rich` / `pointer_churn_hotset` mixed-trace lifetime: v1 `128.0`, v2 `128.0`, earliest promotion v1 `0`, v2 `0`.
- `delta-friendly` / `append_hot_region` mixed-trace lifetime: v1 `47.0`, v2 `128.0`, earliest promotion v1 `48`, v2 `0`.
- `delta-friendly` / `bursty_local_then_scattered` mixed-trace lifetime: v1 `53.0`, v2 `59.0`, earliest promotion v1 `54`, v2 `60`.
- `delta-friendly` / `mixed_hot_cold` mixed-trace lifetime: v1 `22.0`, v2 `42.0`, earliest promotion v1 `23`, v2 `43`.
- `delta-friendly` / `pointer_churn_hotset` mixed-trace lifetime: v1 `128.0`, v2 `128.0`, earliest promotion v1 `0`, v2 `0`.

## Conservative Conclusion
The selector stayed fixed, so any gain here comes from the structured page format itself. That makes Exp18 a direct test of the Exp17 requirement signal rather than another routing tweak.
The current bounded structured requirements still look directionally right. If `STRUCTURED_DELTA_V2` materially extends the structured envelope, the next revision can keep working from evidence rather than guesswork.

**What did we learn that changes the next experiment?**
