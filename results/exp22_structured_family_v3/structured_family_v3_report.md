# Experiment 22 Report — 2026-03-25

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes. The bounded structured-family v3 search found a real structured improvement without touching taxonomy, selector rules, or the irregular family.
2. Progress level: strong narrow progress.
3. What worked in simple words? The search confirmed that the first extra wide slot helps, but the checked structured envelope really needed a larger bounded slot count. The winning candidate `STRUCTURED_DELTA_V3_SLOT8` lifted the refreshed guarded split to `1.887x` on the balanced pool and `1.764x` on churn-heavy mix.
4. What still does not work? The irregular family is still unchanged here, and any remaining RAW promotions below still mark the next blocker after the structured step.
5. What is the real story so far? Exp21 correctly pointed at structured local delta width. Exp22 turned that signal into a bounded search loop instead of a single guess, recorded the weak candidates, and stopped only after the structured side produced a materially stronger checked result.

## Hypothesis
If the remaining structured collapses are still mainly bounded local-delta-width pressure, then a careful v3 slot-count search should produce either a measurable structured win or hard evidence that the bounded slot path is exhausted.

## Design
- Keep taxonomy unchanged.
- Keep the current guarded selector fixed.
- Keep RAW, `STRUCTURED_DELTA_V2`, `IRREGULAR_LINE_V2`, `SPLIT_EXACT_V2`, `REFRESHED_SPLIT_EXACT_V2`, and `REFRESHED_GUARDED_SPLIT_EXACT_V2` as baselines.
- Search bounded `STRUCTURED_DELTA_V3` candidates by increasing the maximum wide local-delta slots and re-run the checked 128-step updates, 128-operation mixed traces, and checked pool mixes.

## Candidate Search

- `STRUCTURED_DELTA_V3_SLOT3` (`3` slots, verdict `partial`): update `mixed_hot_cold` earliest collapse `31`, update `bursty_local_then_scattered` earliest collapse `54`, mixed `mixed_hot_cold` earliest promotion `63`, mixed `bursty_local_then_scattered` earliest promotion `78`, balanced guarded delta `+0.062x`, churn guarded delta `+0.058x`, mostly-structured guarded delta `+0.120x`.
- `STRUCTURED_DELTA_V3_SLOT4` (`4` slots, verdict `partial`): update `mixed_hot_cold` earliest collapse `0`, update `bursty_local_then_scattered` earliest collapse `60`, mixed `mixed_hot_cold` earliest promotion `0`, mixed `bursty_local_then_scattered` earliest promotion `84`, balanced guarded delta `+0.084x`, churn guarded delta `+0.286x`, mostly-structured guarded delta `+0.163x`.
- `STRUCTURED_DELTA_V3_SLOT8` (`8` slots, verdict `winner`): update `mixed_hot_cold` earliest collapse `0`, update `bursty_local_then_scattered` earliest collapse `0`, mixed `mixed_hot_cold` earliest promotion `0`, mixed `bursty_local_then_scattered` earliest promotion `0`, balanced guarded delta `+0.268x`, churn guarded delta `+0.286x`, mostly-structured guarded delta `+0.562x`.

## Key Pool Results

- `STRUCTURED_DELTA_V3_SLOT3` refreshed guarded pool capacities: balanced `1.681x`, churn `1.536x`, mostly-structured `1.923x`.
- `STRUCTURED_DELTA_V3_SLOT4` refreshed guarded pool capacities: balanced `1.703x`, churn `1.764x`, mostly-structured `1.966x`.
- `STRUCTURED_DELTA_V3_SLOT8` refreshed guarded pool capacities: balanced `1.887x`, churn `1.764x`, mostly-structured `2.365x`.

## Remaining Failures

- `mixed-irregular / bursty_local_then_scattered` still collapses on checked updates at step `48`.
- `mixed-irregular / bursty_local_then_scattered` still promotes on checked mixed traces at step `60`.
- `mixed-irregular / mixed_hot_cold` still collapses on checked updates at step `27`.
- `mixed-irregular / mixed_hot_cold` still promotes on checked mixed traces at step `43`.

## Conservative Conclusion
`STRUCTURED_DELTA_V3_SLOT8` is meaningfully better than `STRUCTURED_DELTA_V2` on the checked structured envelope and materially extends the best current split stack.
Partial bounded candidates: `STRUCTURED_DELTA_V3_SLOT3, STRUCTURED_DELTA_V3_SLOT4`.

**What did we learn that changes the next experiment?**
