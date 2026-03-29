# Decisions

- 2026-03-26: keep the Exp30 long pools and traces unchanged so the blocker-signature policy effect stays directly comparable to Exp37.
- 2026-03-26: reproduce `BYTE_GAIN_ADMISSION_V1`, `RETAINED_MARGIN_RETRY2_V1`, `RETAINED_MARGIN_RETRY1_V1`, `RETAINED_PREVIEW_CLASS_RETRY2_V1`, `RETAINED_PREVIEW_CLASS_RETRY1_V1`, `RETAINED_BLOCKER_TIER_RETRY2_V1`, and `RETAINED_BLOCKER_TIER_RETRY1_V1` exactly before judging any retained-blocker-signature rule.
- 2026-03-26: allow only one extra bounded retained signal: the weakest-resident blocker signature, family class plus bytes-saved bucket, from the last rejected spill16 near-miss.
- 2026-03-26: test `RETAINED_BLOCKER_SIGNATURE_RETRY2_V1` first, then `RETAINED_BLOCKER_SIGNATURE_RETRY1_V1` as the only bounded escalation.
