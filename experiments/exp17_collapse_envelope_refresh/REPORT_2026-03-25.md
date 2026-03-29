# Experiment 17 Report — 2026-03-25

## Plain-Language Summary
1. Did this move us closer to the RAM idea? Yes, but narrowly. The selector no longer looks like the bottleneck on this corpus, and the remaining failures now point directly at the page formats.
2. Progress level: partial progress.
3. What worked in simple words? The guarded split still matches the checked-label split exactly on the checked pools (`1.304x` balanced and `1.408x` churn-heavy), so the collapse envelope can now be read as a format problem instead of a routing problem.
4. What still does not work? `append_hot_region`, `bursty_local_then_scattered`, and `mixed_hot_cold` still collapse, and `STRUCTURED_DELTA_V1` now looks like the main remaining blocker.
5. What is the real story so far? The current guarded split is stable enough to pause selector tuning on this corpus. The next useful experiment should change format bounds, not selector rules. The evidence now says the program needs a format-v2 step more than another routing step.

## Hypothesis
If selector tuning is no longer the active bottleneck on the current corpus, then re-measuring the guarded split stack should show the remaining failures coming from bounded page-format pressure rather than routing mistakes.

## Design
- Keep the Exp15 guarded selector fixed. Do not retune thresholds.
- Reuse the checked pointer-heavy, delta-heavy, and mixed-irregular pages only.
- Re-measure 128-step update sequences and 128-operation mixed traces under four baselines:
  - `RAW`
  - `ROUTED_FAMILY_V1`
  - `SPLIT_EXACT_V1`
  - `GUARDED_SELECTOR_SPLIT_V1`
- Attribute each collapse to one bounded pressure family: `base_shift`, `local_delta_width`, `bounded_spill_slack`, `metadata_limit`, or `pattern_not_representable`.

## Metrics
- exact correctness against RAW
- compressed lifetime before RAW promotion
- dominant collapse pressure by family and pattern
- checked pool effective capacity under the guarded split versus checked-label split

## Failure modes
- guarded selector no longer matches the checked-label split on the checked pools
- collapses still look like selector mistakes instead of format pressure
- the evidence points in conflicting directions for the next format step

## Exit criteria
- Machine-readable Exp17 outputs exist under `results/exp17_collapse_envelope_refresh/`: met.
- Current guarded split still matches checked-label split on the checked pools: met.
- Remaining collapses are attributed explicitly: met.

## Current Guarded-Split Reference

- `balanced_structured_irregular_pages`: guarded selector exact `True`, capacity `1.304x`, useful lifetime `50.0`, delta vs checked-label split `+0.000x`.
- `churn_heavy_mix`: guarded selector exact `True`, capacity `1.408x`, useful lifetime `75.0`, delta vs checked-label split `+0.000x`.
- `mostly_structured_pages`: guarded selector exact `True`, capacity `1.389x`, useful lifetime `50.0`, delta vs checked-label split `+0.000x`.

## Remaining Collapse Envelope

- Mixed trace `delta-friendly` / `append_hot_region` via `STRUCTURED_DELTA_V1`: promotes by step `48` with dominant pressure `local_delta_width`.
- Mixed trace `delta-friendly` / `bursty_local_then_scattered` via `STRUCTURED_DELTA_V1`: promotes by step `54` with dominant pressure `local_delta_width`.
- Mixed trace `delta-friendly` / `mixed_hot_cold` via `STRUCTURED_DELTA_V1`: promotes by step `23` with dominant pressure `local_delta_width`.
- Mixed trace `mixed-irregular` / `append_hot_region` via `IRREGULAR_LINE_V1`: promotes by step `48` with dominant pressure `bounded_spill_slack`.
- Mixed trace `mixed-irregular` / `bursty_local_then_scattered` via `IRREGULAR_LINE_V1`: promotes by step `54` with dominant pressure `bounded_spill_slack`.
- Mixed trace `mixed-irregular` / `mixed_hot_cold` via `IRREGULAR_LINE_V1`: promotes by step `23` with dominant pressure `bounded_spill_slack`.
- Mixed trace `pointer-rich` / `append_hot_region` via `STRUCTURED_DELTA_V1`: promotes by step `48` with dominant pressure `local_delta_width`.
- Mixed trace `pointer-rich` / `bursty_local_then_scattered` via `STRUCTURED_DELTA_V1`: promotes by step `54` with dominant pressure `local_delta_width`.
- Mixed trace `pointer-rich` / `mixed_hot_cold` via `STRUCTURED_DELTA_V1`: promotes by step `23` with dominant pressure `local_delta_width`.
- Update stream `delta-friendly` / `append_hot_region` (point_write_word) via `STRUCTURED_DELTA_V1`: collapses by step `48` with dominant pressure `local_delta_width`.
- Update stream `delta-friendly` / `bursty_local_then_scattered` (point_write_word) via `STRUCTURED_DELTA_V1`: collapses by step `42` with dominant pressure `local_delta_width`.
- Update stream `delta-friendly` / `mixed_hot_cold` (point_write_word) via `STRUCTURED_DELTA_V1`: collapses by step `23` with dominant pressure `local_delta_width`.
- Update stream `mixed-irregular` / `append_hot_region` (point_write_word) via `IRREGULAR_LINE_V1`: collapses by step `48` with dominant pressure `bounded_spill_slack`.
- Update stream `mixed-irregular` / `bursty_local_then_scattered` (point_write_word) via `IRREGULAR_LINE_V1`: collapses by step `42` with dominant pressure `bounded_spill_slack`.
- Update stream `mixed-irregular` / `mixed_hot_cold` (point_write_word) via `IRREGULAR_LINE_V1`: collapses by step `23` with dominant pressure `bounded_spill_slack`.
- Update stream `pointer-rich` / `append_hot_region` (point_write_word) via `STRUCTURED_DELTA_V1`: collapses by step `48` with dominant pressure `local_delta_width`.
- Update stream `pointer-rich` / `bursty_local_then_scattered` (point_write_word) via `STRUCTURED_DELTA_V1`: collapses by step `42` with dominant pressure `local_delta_width`.
- Update stream `pointer-rich` / `mixed_hot_cold` (point_write_word) via `STRUCTURED_DELTA_V1`: collapses by step `23` with dominant pressure `local_delta_width`.

## Family Synthesis

- `mixed-irregular` via `IRREGULAR_LINE_V1`:. Dominant update pressure `bounded_spill_slack`, dominant mixed-trace pressure `bounded_spill_slack`, earliest mixed-trace collapse `mixed_hot_cold` at step `23`, recommended next step `irregular-family v2 later`.
  The spill/slack requirement is still justified, but one spill line is not enough on the remaining irregular collapses.
- `delta-friendly` via `STRUCTURED_DELTA_V1`: main blocker. Dominant update pressure `local_delta_width`, dominant mixed-trace pressure `local_delta_width`, earliest mixed-trace collapse `mixed_hot_cold` at step `23`, recommended next step `structured-family v2 first`.
  Current bounds still look directionally right, but the structured family now needs more than one wide local pressure release on the hard append and scatter patterns.
- `pointer-rich` via `STRUCTURED_DELTA_V1`:. Dominant update pressure `local_delta_width`, dominant mixed-trace pressure `local_delta_width`, earliest mixed-trace collapse `mixed_hot_cold` at step `23`, recommended next step `structured-family v2 first`.
  Current bounds still look directionally right, but the structured family now needs more than one wide local pressure release on the hard append and scatter patterns.

## Conservative Conclusion
The checked guarded selector still matches the checked-label split exactly on pool-level RAM-relief metrics, so the remaining envelope is no longer a selector story on this corpus.
The real blocker now looks like `STRUCTURED_DELTA_V1`.
The next useful format step is `structured-family v2 first`. The current bounded requirements still look directionally correct, but the collapse evidence says at least one more bounded pressure release is needed before the compressed family can stay live for the hard append and scatter patterns.

**What did we learn that changes the next experiment?**
