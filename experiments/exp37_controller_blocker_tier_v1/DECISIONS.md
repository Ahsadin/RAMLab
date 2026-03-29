# Decisions

- 2026-03-26: keep the Exp30 long pools and traces unchanged so the blocker-tier policy effect stays directly comparable to Exp36.
- 2026-03-26: reproduce `BYTE_GAIN_ADMISSION_V1`, `RETAINED_MARGIN_RETRY2_V1`, `RETAINED_MARGIN_RETRY1_V1`, `RETAINED_PREVIEW_CLASS_RETRY2_V1`, and `RETAINED_PREVIEW_CLASS_RETRY1_V1` exactly before judging any retained-blocker-tier rule.
- 2026-03-26: allow only one extra bounded retained signal: the weakest-resident blocker tier from the last rejected spill16 near-miss.
- 2026-03-26: test `RETAINED_BLOCKER_TIER_RETRY2_V1` first, then `RETAINED_BLOCKER_TIER_RETRY1_V1` as the only bounded escalation.
