# Experiment 24 Report — 2026-03-25

## Plain-Language Summary
1. Did the Exp23 winner survive broader validation strongly enough to matter? Partly. It stayed exact and stable on the broader existing realworld pages, but the adversarial spill-heavy extension exposed a new bounded irregular failure mode.
2. Progress level: partial progress.
3. What held up? On the broader existing corpus, the fixed guarded winner kept exact correctness at `1.000`, had routed-compressed hit rate `1.000`, and showed no new update-sequence or mixed-trace RAW fallback.
4. What broke? The deterministic adversarial spill-heavy pages still route to `mixed-irregular`, still start compressed under the Exp23 winner, but `REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8` now hits RAW at update step `27` and mixed-trace step `40` on the first broader failure cases.
5. What is the honest conclusion? The Exp23 stack is not just a checked-corpus mirage, because it survives the wider existing pages. But it is not yet robust enough for a controller or deployment-style next study, because bounded spill-budget exhaustion is now a reproducible broader failure mode.

## Hypothesis
If the Exp23 winner is genuinely robust, then holding formats and selector fixed should keep exactness and live compressed residency on broader existing pages and on bounded-relevant adversarial spill-heavy extensions. If not, the broader study should surface the next real failure mode.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V3_SPILL8` fixed.
- Compare only the requested stacks: `RAW`, `IRREGULAR_LINE_V2`, `IRREGULAR_LINE_V3_SPILL8`, `REFRESHED_GUARDED_SPLIT_EXACT_V3_SLOT8`, `REFRESHED_SPLIT_EXACT_V4_SPILL8`, and `REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8`.
- Validate on all existing fixture pages, deterministic adversarial spill-heavy pages, and larger mixed pools than Exp23.

## Broader Existing Pages
- `REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8`: page count `34`, started-compressed fraction `0.294`, routed-compressed hit rate `1.000`, update RAW fallback rate `0.000`, mixed RAW fallback rate `0.000`.
- `REFRESHED_GUARDED_SPLIT_EXACT_V3_SLOT8`: routed-compressed hit rate `1.000`, mixed RAW fallback rate `0.100`.
- No new broader-existing failure appeared under `REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8`.

## Adversarial Spill-Heavy Pages
- `REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8`: page count `6`, routed-compressed hit rate `1.000`, update RAW fallback rate `0.333`, mixed RAW fallback rate `0.333`.
- Adversarial failure: `spill4_seed1` / `mixed_trace` / `bursty_local_then_scattered` failed at step `114` with starting spill lines `4`.
- Adversarial failure: `spill4_seed1` / `update_sequence` / `bursty_local_then_scattered` failed at step `72` with starting spill lines `4`.
- Adversarial failure: `spill4_seed7` / `mixed_trace` / `bursty_local_then_scattered` failed at step `114` with starting spill lines `4`.
- Adversarial failure: `spill4_seed7` / `update_sequence` / `bursty_local_then_scattered` failed at step `72` with starting spill lines `4`.
- Adversarial failure: `spill8_seed1` / `mixed_trace` / `append_hot_region` failed at step `40` with starting spill lines `8`.
- Adversarial failure: `spill8_seed1` / `mixed_trace` / `mixed_hot_cold` failed at step `43` with starting spill lines `8`.
- Adversarial failure: `spill8_seed1` / `mixed_trace` / `bursty_local_then_scattered` failed at step `54` with starting spill lines `8`.
- Adversarial failure: `spill8_seed1` / `update_sequence` / `mixed_hot_cold` failed at step `27` with starting spill lines `8`.

## Larger Pool Results
- `adversarial_spill_heavy_18`: guarded v4 `1.343x`, guarded v3 `1.224x`, checked-label split v4 `1.343x`, direct irregular v3 `1.325x`, guarded v4 delta vs guarded v3 `+0.119x`.
- `background_heavy_existing_24`: guarded v4 `1.215x`, guarded v3 `1.204x`, checked-label split v4 `1.215x`, direct irregular v3 `1.262x`, guarded v4 delta vs guarded v3 `+0.011x`.
- `existing_target_plus_background_18`: guarded v4 `1.212x`, guarded v3 `1.198x`, checked-label split v4 `1.212x`, direct irregular v3 `1.24x`, guarded v4 delta vs guarded v3 `+0.014x`.

## Conservative Conclusion
The Exp23 winner survives the broader existing realworld pages strongly enough to count as a real result, not a checked-corpus fluke.
But the broader adversarial extension also found the next bounded irregular cliff: once spill-heavy mixed-irregular pages push beyond the fixed spill budget, the current best split still falls back to RAW.

**What did we learn that changes the next experiment?**
