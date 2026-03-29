# Decisions

- 2026-03-26: keep the Exp30 long pools and traces unchanged so the blocker-continuity policy effect stays directly comparable to Exp38.
- 2026-03-26: reproduce `BYTE_GAIN_ADMISSION_V1`, `RETAINED_BLOCKER_TIER_RETRY2_V1`, `RETAINED_BLOCKER_TIER_RETRY1_V1`, `RETAINED_BLOCKER_SIGNATURE_RETRY2_V1`, and `RETAINED_BLOCKER_SIGNATURE_RETRY1_V1` exactly before judging any retained-blocker-continuity rule.
- 2026-03-26: allow only one extra bounded retained signal: blocker continuity from the last rejected spill16 near-miss, using only a tiny proof that the same exact blocker persisted across retries.
- 2026-03-26: test `RETAINED_BLOCKER_CONTINUITY_RETRY2_V1` first, then `RETAINED_BLOCKER_CONTINUITY_RETRY1_V1` as the only bounded escalation.
