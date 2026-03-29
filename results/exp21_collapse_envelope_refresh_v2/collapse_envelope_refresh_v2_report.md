# Experiment 21 Report — 2026-03-25

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes, but mainly by clarifying the next blocker. The best current split stack still gives the same checked RAM-relief as the refreshed checked-label split, so the remaining failures now point at the formats themselves.
2. Progress level: partial progress.
3. What worked in simple words? `append_hot_region` stays fixed under the best current split stack, and the refreshed guarded split still reaches `1.619x` on the balanced pool and `1.478x` on churn-heavy mix.
4. What still does not work? `bursty_local_then_scattered` and `mixed_hot_cold` still promote pages back to RAW across both routed families, and `STRUCTURED_DELTA_V2` now looks like the dominant blocker.
5. What is the real story so far? Selector tuning can stay paused on this corpus. The best exact split stack is useful enough to keep, but not finished enough to stop architecture work. Both v2 families still need another bounded format step, with the structured side first.

## Hypothesis
If selector tuning is no longer the active bottleneck on the current corpus, then re-measuring the best current split stack should show the remaining failures mapping cleanly to bounded format pressure in the v2 families.

## Design
- Keep the current guarded selector rules fixed. Do not retune thresholds.
- Keep `STRUCTURED_DELTA_V2` and `IRREGULAR_LINE_V2` fixed. Do not change either family implementation.
- Re-measure the checked 128-step update sequences and 128-operation mixed traces under five baselines:
  - `RAW`
  - `STRUCTURED_DELTA_V2`
  - `IRREGULAR_LINE_V2`
  - `SPLIT_EXACT_V2`
  - `REFRESHED_GUARDED_SPLIT_EXACT_V2`
- Attribute each remaining collapse to `structured local delta width`, `irregular spill/slack pressure`, `metadata limit`, or `pattern not representable`.

## Metrics
- exact correctness against RAW
- compressed lifetime before RAW promotion
- dominant collapse pressure by routed family
- best-stack checked-pool effective capacity versus refreshed checked-label split and versus `SPLIT_EXACT_V2`

## Failure modes
- the guarded best stack no longer matches the refreshed checked-label split on the checked pools
- collapse causes remain ambiguous after the v2 family changes
- the evidence stops being clear about whether the next step should be structured v3, irregular v3, or both

## Exit criteria
- Machine-readable Exp21 outputs exist under `results/exp21_collapse_envelope_refresh_v2/`: met.
- Best current guarded split still matches refreshed checked-label split on the checked pools: met.
- Remaining collapses are attributed explicitly under the v2 families: met.

## Best Current Split Reference
- Exact correctness against `RAW`: `held across updates, mixed traces, and checked pools`.

- `balanced_structured_irregular_pages`: best guarded split exact `True`, capacity `1.619x`, useful lifetime `93.5`, delta vs refreshed checked-label split `+0.000x`, delta vs `SPLIT_EXACT_V2` `+0.097x`.
- `churn_heavy_mix`: best guarded split exact `True`, capacity `1.478x`, useful lifetime `85.0`, delta vs refreshed checked-label split `+0.000x`, delta vs `SPLIT_EXACT_V2` `+0.020x`.
- `mostly_structured_pages`: best guarded split exact `True`, capacity `1.803x`, useful lifetime `93.5`, delta vs refreshed checked-label split `+0.000x`, delta vs `SPLIT_EXACT_V2` `+0.000x`.

## Remaining Collapse Envelope

- Mixed trace `delta-friendly` / `bursty_local_then_scattered` via `STRUCTURED_DELTA_V2`: promotes by step `60` with dominant pressure `local_delta_width`.
- Mixed trace `delta-friendly` / `mixed_hot_cold` via `STRUCTURED_DELTA_V2`: promotes by step `43` with dominant pressure `local_delta_width`.
- Mixed trace `mixed-irregular` / `bursty_local_then_scattered` via `IRREGULAR_LINE_V2`: promotes by step `60` with dominant pressure `bounded_spill_slack`.
- Mixed trace `mixed-irregular` / `mixed_hot_cold` via `IRREGULAR_LINE_V2`: promotes by step `43` with dominant pressure `bounded_spill_slack`.
- Mixed trace `pointer-rich` / `bursty_local_then_scattered` via `STRUCTURED_DELTA_V2`: promotes by step `60` with dominant pressure `local_delta_width`.
- Mixed trace `pointer-rich` / `mixed_hot_cold` via `STRUCTURED_DELTA_V2`: promotes by step `43` with dominant pressure `local_delta_width`.
- Update stream `delta-friendly` / `bursty_local_then_scattered` via `STRUCTURED_DELTA_V2`: collapses by step `48` with dominant pressure `local_delta_width`.
- Update stream `delta-friendly` / `mixed_hot_cold` via `STRUCTURED_DELTA_V2`: collapses by step `27` with dominant pressure `local_delta_width`.
- Update stream `mixed-irregular` / `bursty_local_then_scattered` via `IRREGULAR_LINE_V2`: collapses by step `48` with dominant pressure `bounded_spill_slack`.
- Update stream `mixed-irregular` / `mixed_hot_cold` via `IRREGULAR_LINE_V2`: collapses by step `27` with dominant pressure `bounded_spill_slack`.
- Update stream `pointer-rich` / `bursty_local_then_scattered` via `STRUCTURED_DELTA_V2`: collapses by step `48` with dominant pressure `local_delta_width`.
- Update stream `pointer-rich` / `mixed_hot_cold` via `STRUCTURED_DELTA_V2`: collapses by step `27` with dominant pressure `local_delta_width`.

## Family Synthesis

- `irregular-family` via `IRREGULAR_LINE_V2`. Checked pages `1`, dominant update pressure `bounded_spill_slack`, dominant mixed-trace pressure `bounded_spill_slack`, earliest mixed-trace collapse `mixed_hot_cold` at step `43`, recommended next step `both, with irregular-family v3 after the structured step`.
  The current bounded irregular requirements still look right. The second spill line fixed `append_hot_region`, but the remaining bursty and mixed-hot-cold cases still need another bounded spill/slack release or a larger irregular redesign.
- `structured-family` via `STRUCTURED_DELTA_V2`: main blocker. Checked pages `2`, dominant update pressure `local_delta_width`, dominant mixed-trace pressure `local_delta_width`, earliest mixed-trace collapse `mixed_hot_cold` at step `43`, recommended next step `both, with structured-family v3 first`.
  The current bounded structured requirements still look right. The v2 extra wide-slot change fixed `append_hot_region`, but `bursty_local_then_scattered` and `mixed_hot_cold` still need another bounded local-delta release before architecture changes can pause.

## Conservative Conclusion
The guarded selector still matches the refreshed checked-label split on the checked pools, so selector tuning can stay paused on this corpus.
The dominant blocker is `STRUCTURED_DELTA_V2`, but the remaining evidence says both routed families still need another bounded format step.
The current bounded requirements still look directionally right. The next step should be `structured-family v3` first and `irregular-family v3` after that, not another selector change.
The best current split stack is not strong enough to pause architecture changes and focus elsewhere. It already looks useful enough to keep as the best checked exact stack, but the remaining bursty and mixed-hot-cold RAW promotions still define the active bottleneck.

**What did we learn that changes the next experiment?**
