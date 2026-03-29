# Experiment 28 Report — 2026-03-26

## Plain-Language Summary
1. Did the Exp27 winner survive materially broader fixed-stack validation strongly enough to justify the next controller-style study? No. It stayed clean on the available real existing pages and on the broader structured slot8 boundary set, but the next irregular spill14 frontier now fails after a routed compressed start.
2. Progress level: partial progress.
3. What held up? `REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14` stayed exact on all `34` existing repo pages and all `12` broadened structured slot8 boundary pages.
4. What broke? The new exact irregular frontier pages at `spill13` and `spill14` still route to `mixed-irregular`, start compressed under the Exp27 winner, and then `REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14` collapses as early as update step `31` and mixed-trace step `40`.
5. What is the honest conclusion? Exp27 was a real bounded improvement over spill12, but the fixed stack is still not broad enough for a controller or deployment study because the next spill frontier now appears under broader fixed-stack stress.

## Hypothesis
If the Exp27 winner is strong enough for the next study, then holding the fixed stack should preserve exactness and useful compressed residency across the full existing repo corpus, a broader structured slot8 boundary set, a spill14 irregular frontier set, and larger mixed pools.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V5_SPILL14` fixed.
- Compare only the six requested fixed-stack baselines.
- Broaden the structured slot8 boundary set, broaden the irregular frontier to `spill13` and `spill14`, and add larger mixed pool combinations than Exp27.

## Existing Pages
- `REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14`: page count `34`, routed-compressed hit rate `1.000`, update RAW fallback rate `0.000`, mixed RAW fallback rate `0.000`.

## Structured Boundary Pages
- `REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14`: page count `12`, routed-compressed hit rate `1.000`, update RAW fallback rate `0.000`, mixed RAW fallback rate `0.000`.
- No broadened structured slot8 page exposed a new fixed-stack failure.

## Irregular Spill14 Frontier
- `IRREGULAR_LINE_V4_SPILL12`: started compressed fraction `0.000`, update RAW fallback `0.000`, mixed RAW fallback `0.000`.
- `IRREGULAR_LINE_V5_SPILL14`: started compressed fraction `1.000`, update RAW fallback `0.625`, mixed RAW fallback `0.500`, earliest update collapse `31`, earliest mixed promotion `40`.
- `REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12`: started compressed fraction `0.000`, update RAW fallback `0.000`, mixed RAW fallback `0.000`.
- `REFRESHED_SPLIT_EXACT_V6_SPILL14`: started compressed fraction `1.000`, update RAW fallback `0.625`, mixed RAW fallback `0.500`, earliest update collapse `31`, earliest mixed promotion `40`.
- `REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14`: started compressed fraction `1.000`, update RAW fallback `0.625`, mixed RAW fallback `0.500`, earliest update collapse `31`, earliest mixed promotion `40`.
- The older spill12 baselines avoid this frontier mostly by refusing to start compressed. The Exp27 winner exposes the next cliff because it keeps these pages compressed first.
- Irregular frontier failure: `spill14_seed1` / `update_sequence` / `mixed_hot_cold` failed at step `31`.
- Irregular frontier failure: `spill14_seed11` / `update_sequence` / `mixed_hot_cold` failed at step `31`.
- Irregular frontier failure: `spill14_seed13` / `update_sequence` / `mixed_hot_cold` failed at step `31`.
- Irregular frontier failure: `spill14_seed7` / `update_sequence` / `mixed_hot_cold` failed at step `31`.
- Irregular frontier failure: `spill14_seed1` / `mixed_trace` / `append_hot_region` failed at step `40`.
- Irregular frontier failure: `spill14_seed1` / `update_sequence` / `append_hot_region` failed at step `40`.
- Irregular frontier failure: `spill13_seed1` / `mixed_trace` / `append_hot_region` failed at step `48`.
- Irregular frontier failure: `spill13_seed1` / `update_sequence` / `append_hot_region` failed at step `48`.
- Irregular frontier failure: `spill13_seed11` / `mixed_trace` / `append_hot_region` failed at step `48`.
- Irregular frontier failure: `spill13_seed11` / `update_sequence` / `append_hot_region` failed at step `48`.

## Larger Pool Results
- `boundary_crossfire_mix_46`: RAW `1.0x`, irregular v4 `1.294x`, irregular v5 `1.343x`, guarded v5 `1.269x`, split v6 `1.316x`, guarded v6 `1.316x`, guarded v6 minus guarded v5 `+0.047x`.
- `boundary_pressure_mix_34`: RAW `1.0x`, irregular v4 `1.354x`, irregular v5 `1.428x`, guarded v5 `1.403x`, split v6 `1.482x`, guarded v6 `1.482x`, guarded v6 minus guarded v5 `+0.079x`.
- `existing_all_pages_34`: RAW `1.0x`, irregular v4 `1.252x`, irregular v5 `1.253x`, guarded v5 `1.178x`, split v6 `1.178x`, guarded v6 `1.178x`, guarded v6 minus guarded v5 `+0.000x`.
- `full_stack_mix_54`: RAW `1.0x`, irregular v4 `1.286x`, irregular v5 `1.327x`, guarded v5 `1.278x`, split v6 `1.318x`, guarded v6 `1.318x`, guarded v6 minus guarded v5 `+0.040x`.

## Conservative Conclusion
The fixed Exp27 winner still matters because it preserves exactness and compressed residency on the full existing repo corpus and on a broader structured slot8 boundary set.
But it does not yet survive materially broader fixed-stack validation strongly enough to justify the next controller or deployment-style study, because the new spill14 irregular frontier now fails reproducibly after a routed compressed start.

**What did we learn that changes the next experiment?**
