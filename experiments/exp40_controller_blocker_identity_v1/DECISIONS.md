# Decisions

- 2026-03-26: keep the Exp30 long pools and traces unchanged so the blocker-identity policy effect stays directly comparable to Exp39.
- 2026-03-26: reproduce `BYTE_GAIN_ADMISSION_V1`, `RETAINED_BLOCKER_SIGNATURE_RETRY2_V1`, `RETAINED_BLOCKER_SIGNATURE_RETRY1_V1`, `RETAINED_BLOCKER_CONTINUITY_RETRY2_V1`, and `RETAINED_BLOCKER_CONTINUITY_RETRY1_V1` exactly before judging any retained-blocker-identity rule.
- 2026-03-26: allow only one extra bounded retained signal: the weakest-resident blocker slot from the last rejected spill16 near-miss.
- 2026-03-26: test `RETAINED_BLOCKER_IDENTITY_RETRY2_V1` first, then `RETAINED_BLOCKER_IDENTITY_RETRY1_V1` as the only bounded escalation.
