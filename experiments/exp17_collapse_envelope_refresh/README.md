# Experiment 17 README

## Hypothesis
If selector tuning is no longer the active bottleneck on the current corpus, the remaining failures should now map cleanly to bounded page-format pressure.

## Design
- Keep the Exp15 guarded selector fixed.
- Reuse the checked pointer-heavy, delta-heavy, and mixed-irregular pages.
- Re-measure 128-step update sequences and 128-operation mixed traces under `RAW`, `ROUTED_FAMILY_V1`, `SPLIT_EXACT_V1`, and `GUARDED_SELECTOR_SPLIT_V1`.
- Attribute each collapse to `base_shift`, `local_delta_width`, `bounded_spill_slack`, `metadata_limit`, or `pattern_not_representable`.

## Metrics
- exact correctness
- compressed lifetime before RAW promotion
- dominant collapse pressure
- guarded-split checked-pool capacity vs checked-label split

## Failure modes
- selector still changes the checked split result
- collapse causes remain ambiguous
- next-step recommendation stays unclear

## Exit criteria
- Save machine-readable outputs under `results/exp17_collapse_envelope_refresh/`.
- Refresh `experiments/exp17_collapse_envelope_refresh/REPORT_2026-03-25.md`.
- Keep regressions visible.

**What did we learn that changes the next experiment?**
