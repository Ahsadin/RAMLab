# Experiment 19 Report — 2026-03-25

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes. The irregular-family v2 change extends live compressed lifetime on the checked irregular pages without touching selector rules or redesigning the structured family.
2. Progress level: strong narrow progress.
3. What worked in simple words? Allowing one more bounded spill line kept the checked irregular pages compressed for longer, and the guarded split using v2 reached `1.619x` on the balanced pool and `1.478x` on the churn-heavy pool.
4. What still does not work? This does not change the remaining structured collapse cases, and any irregular patterns still listed below still need another format step.
5. What is the real story so far? Exp17 said the irregular side mainly needed one more bounded spill release. Exp19 tests that directly. The result shows whether that exact bounded change is enough to extend usable compressed residency before a larger irregular redesign.

## Hypothesis
If the remaining irregular collapses mainly need one more bounded spill line, then `IRREGULAR_LINE_V2` should extend irregular compressed lifetime and improve the split stacks that route into the irregular family.

## Design
- Keep the current guarded selector fixed.
- Implement `IRREGULAR_LINE_V2` with the same slot logic as v1 and one additional bounded spill line.
- Reuse the checked 128-step update sequences, 128-operation mixed traces, and checked page-pool mixes.
- Compare against `RAW`, `IRREGULAR_LINE_V1`, `STRUCTURED_DELTA_V2`, `SPLIT_EXACT_V1`, and guarded selector split baselines.

## Exact Correctness
- Exact correctness against `RAW`: `held across updates, mixed traces, and pool mixes`.

## Key Pool Results

- `balanced_structured_irregular_pages`: `IRREGULAR_LINE_V2` vs v1 `+0.220x`, `SPLIT_EXACT_V3` vs current split `+0.097x`, guarded split v3 vs current guarded `+0.097x`.
- `churn_heavy_mix`: `IRREGULAR_LINE_V2` vs v1 `+0.047x`, `SPLIT_EXACT_V3` vs current split `+0.020x`, guarded split v3 vs current guarded `+0.020x`.
- `mostly_structured_pages`: `IRREGULAR_LINE_V2` vs v1 `+0.242x`, `SPLIT_EXACT_V3` vs current split `+0.000x`, guarded split v3 vs current guarded `+0.000x`.

## Irregular Collapse Envelope

- Collapse disappeared under `IRREGULAR_LINE_V2`: `append_hot_region`.
- Remaining irregular collapse under `IRREGULAR_LINE_V2`: `bursty_local_then_scattered -> step 60`.
- Remaining irregular collapse under `IRREGULAR_LINE_V2`: `mixed_hot_cold -> step 43`.

## Irregular Lifetime Change

- `append_hot_region` update lifetime: v1 `47.0`, v2 `128.0`, earliest collapse v1 `48`, v2 `0`.
- `append_hot_region` mixed-trace lifetime: v1 `47.0`, v2 `128.0`, earliest promotion v1 `48`, v2 `0`.
- `bursty_local_then_scattered` update lifetime: v1 `41.0`, v2 `47.0`, earliest collapse v1 `42`, v2 `48`.
- `bursty_local_then_scattered` mixed-trace lifetime: v1 `53.0`, v2 `59.0`, earliest promotion v1 `54`, v2 `60`.
- `mixed_hot_cold` update lifetime: v1 `22.0`, v2 `26.0`, earliest collapse v1 `23`, v2 `27`.
- `mixed_hot_cold` mixed-trace lifetime: v1 `22.0`, v2 `42.0`, earliest promotion v1 `23`, v2 `43`.
- `pointer_churn_hotset` update lifetime: v1 `128.0`, v2 `128.0`, earliest collapse v1 `0`, v2 `0`.
- `pointer_churn_hotset` mixed-trace lifetime: v1 `128.0`, v2 `128.0`, earliest promotion v1 `0`, v2 `0`.

## Conservative Conclusion
The selector and structured family stayed fixed, so any gain here comes from the irregular page format itself.
The current bounded irregular requirements still look directionally right. If `IRREGULAR_LINE_V2` materially extends the irregular envelope, the next revision can keep working from evidence rather than guesswork.

**What did we learn that changes the next experiment?**
