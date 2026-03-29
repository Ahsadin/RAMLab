# Experiment 23 Report — 2026-03-25

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes. The bounded irregular-family v3 search found a real irregular improvement while keeping taxonomy, selector routing, and the structured-family v3 winner fixed.
2. Progress level: strong narrow progress.
3. What worked in simple words? The checked irregular failures were really bounded spill pressure. The winning candidate `IRREGULAR_LINE_V3_SPILL8` kept those pages compressed longer and lifted the refreshed guarded split from `1.887x` to `1.997x` on the balanced pool and from `1.764x` to `1.888x` on churn-heavy mix.
4. What still does not work? Any remaining RAW promotions listed below still mark the next blocker after this bounded irregular step.
5. What is the real story so far? Exp21 correctly pointed at bounded spill and slack pressure on the irregular side. Exp23 turned that into a bounded search loop, recorded the weak candidates, and stopped only after the irregular path produced a materially stronger checked result.

## Hypothesis
If the remaining mixed-irregular collapses are mainly bounded spill-line pressure, then a careful `IRREGULAR_LINE_V3` spill-budget search should produce either a measurable exact irregular win or hard evidence that this bounded path is exhausted.

## Design
- Keep taxonomy unchanged.
- Keep the guarded selector fixed.
- Keep the structured side fixed at `STRUCTURED_DELTA_V3_SLOT8`.
- Keep RAW, `IRREGULAR_LINE_V2`, and the refreshed split baselines as comparison points.
- Search bounded `IRREGULAR_LINE_V3` candidates by increasing the maximum spill-line budget while keeping spill slack fixed at 24 bytes.
- Re-run the checked 128-step updates, 128-operation mixed traces, and checked page-pool mixes after each bounded candidate.

## Candidate Search

- `IRREGULAR_LINE_V3_SPILL3` (`3` spill lines, slack `24` bytes, verdict `partial`): update `mixed_hot_cold` earliest collapse `31`, update `bursty_local_then_scattered` earliest collapse `54`, mixed `mixed_hot_cold` earliest promotion `63`, mixed `bursty_local_then_scattered` earliest promotion `78`, balanced guarded delta `+0.028x`, churn guarded delta `+0.028x`, mostly-structured guarded delta `+0.000x`.
- `IRREGULAR_LINE_V3_SPILL5` (`5` spill lines, slack `24` bytes, verdict `partial`): update `mixed_hot_cold` earliest collapse `0`, update `bursty_local_then_scattered` earliest collapse `66`, mixed `mixed_hot_cold` earliest promotion `0`, mixed `bursty_local_then_scattered` earliest promotion `90`, balanced guarded delta `+0.047x`, churn guarded delta `+0.124x`, mostly-structured guarded delta `+0.000x`.
- `IRREGULAR_LINE_V3_SPILL8` (`8` spill lines, slack `24` bytes, verdict `winner`): update `mixed_hot_cold` earliest collapse `0`, update `bursty_local_then_scattered` earliest collapse `0`, mixed `mixed_hot_cold` earliest promotion `0`, mixed `bursty_local_then_scattered` earliest promotion `0`, balanced guarded delta `+0.110x`, churn guarded delta `+0.124x`, mostly-structured guarded delta `+0.000x`.

## Key Pool Results

- `IRREGULAR_LINE_V3_SPILL3` refreshed guarded pool capacities: balanced `1.915x`, churn `1.792x`, mostly-structured `2.365x`.
- `IRREGULAR_LINE_V3_SPILL5` refreshed guarded pool capacities: balanced `1.934x`, churn `1.888x`, mostly-structured `2.365x`.
- `IRREGULAR_LINE_V3_SPILL8` refreshed guarded pool capacities: balanced `1.997x`, churn `1.888x`, mostly-structured `2.365x`.

## Remaining Failures

- No checked mixed-irregular failures remained under the winning bounded irregular candidate.

## Conservative Conclusion
`IRREGULAR_LINE_V3_SPILL8` is meaningfully better than `IRREGULAR_LINE_V2` on the checked mixed-irregular envelope and materially extends the best current split stack.
Partial bounded candidates: `IRREGULAR_LINE_V3_SPILL3, IRREGULAR_LINE_V3_SPILL5`.

**What did we learn that changes the next experiment?**
