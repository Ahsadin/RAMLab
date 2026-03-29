# Experiment 26 Report — 2026-03-26

## Plain-Language Summary
1. Did the Exp25 winner survive materially broader fixed-stack validation strongly enough to matter? Partly. It stayed clean on the broader existing pages and on the new structured boundary pages, but a new irregular spill12 boundary appeared.
2. Progress level: partial progress.
3. What held up? The fixed guarded winner stayed exact on the 34 real existing pages and also stayed exact on the new structured local-delta boundary pages.
4. What broke? The new exact `spill12` mixed-irregular boundary pages still route to `mixed-irregular`, still start compressed under the Exp25 winner, but `REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12` now hits RAW at update step `31` and mixed-trace step `40` on the first new broader failures.
5. What is the honest conclusion? Exp25 was a real win, not a fluke, because it still survives the existing corpus and the structured boundary extension. But the fixed stack is not yet broad enough for a controller study, because the next irregular spill boundary now shows up under materially broader validation.

## Hypothesis
If the Exp25 winner is genuinely robust enough for the next study, then holding the fixed stack should preserve exactness and live compressed residency across broader existing pages, new structured slot8 boundary pages, new irregular spill12 boundary pages, and larger mixed pools.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V4_SPILL12` fixed.
- Compare only the fixed-stack baselines requested for Exp26.
- Validate on all existing pages, new structured local-delta boundary pages, new irregular spill boundary pages, and larger mixed pools than Exp25.

## Existing Pages
- `REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12`: page count `34`, routed-compressed hit rate `1.000`, update RAW fallback rate `0.000`, mixed RAW fallback rate `0.000`.

## Structured Boundary Pages
- `REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12`: page count `6`, routed-compressed hit rate `1.000`, update RAW fallback rate `0.000`, mixed RAW fallback rate `0.000`.
- No new structured local-delta boundary failure appeared under the fixed winner.

## Irregular Boundary Pages
- `REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8`: started compressed fraction `0.000`, routed-compressed hit rate `0.000`, update RAW fallback `0.000`, mixed RAW fallback `0.000`.
- `REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12`: page count `4`, routed-compressed hit rate `1.000`, started compressed fraction `1.000`, update RAW fallback rate `0.750`, mixed RAW fallback rate `0.750`.
- The older guarded v4 baseline avoids this boundary only by refusing to start compressed on these pages; the new cliff appears once the winner actually keeps them compressed.
- Irregular boundary failure: `spill12_seed1` / `mixed_trace` / `append_hot_region` failed at step `40`.
- Irregular boundary failure: `spill12_seed1` / `mixed_trace` / `bursty_local_then_scattered` failed at step `54`.
- Irregular boundary failure: `spill12_seed1` / `mixed_trace` / `mixed_hot_cold` failed at step `63`.
- Irregular boundary failure: `spill12_seed1` / `update_sequence` / `mixed_hot_cold` failed at step `31`.
- Irregular boundary failure: `spill12_seed1` / `update_sequence` / `append_hot_region` failed at step `40`.
- Irregular boundary failure: `spill12_seed1` / `update_sequence` / `bursty_local_then_scattered` failed at step `54`.
- Irregular boundary failure: `spill12_seed11` / `mixed_trace` / `append_hot_region` failed at step `40`.
- Irregular boundary failure: `spill12_seed11` / `mixed_trace` / `bursty_local_then_scattered` failed at step `54`.

## Larger Pool Results
- `boundary_heavy_mix_28`: guarded v5 `1.403x`, guarded v4 `1.37x`, split v5 `1.403x`, direct irregular v4 `1.396x`, guarded v5 delta vs guarded v4 `+0.033x`.
- `existing_all_pages_34`: guarded v5 `1.177x`, guarded v4 `1.177x`, split v5 `1.177x`, direct irregular v4 `1.251x`, guarded v5 delta vs guarded v4 `+0.000x`.
- `full_stack_mix_44`: guarded v5 `1.253x`, guarded v4 `1.237x`, split v5 `1.253x`, direct irregular v4 `1.29x`, guarded v5 delta vs guarded v4 `+0.016x`.

## Conservative Conclusion
The Exp25 winner still matters because it survives the real existing pages and the structured boundary extension cleanly.
But the first materially broader fixed-stack validation also found the next reproducible cliff: the guarded v5 stack still falls back on exact mixed-irregular pages that start right at the new spill12 boundary.

**What did we learn that changes the next experiment?**
