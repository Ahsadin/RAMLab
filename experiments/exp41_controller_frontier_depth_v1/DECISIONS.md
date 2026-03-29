# Decisions

- 2026-03-26: keep the Exp30 long pools and traces unchanged so the frontier-depth policy effect stays directly comparable to Exp40.
- 2026-03-26: reproduce `BYTE_GAIN_ADMISSION_V1`, `RETAINED_BLOCKER_CONTINUITY_RETRY2_V1`, `RETAINED_BLOCKER_CONTINUITY_RETRY1_V1`, `RETAINED_BLOCKER_IDENTITY_RETRY2_V1`, and `RETAINED_BLOCKER_IDENTITY_RETRY1_V1` exactly before judging any retained-frontier-depth rule.
- 2026-03-26: allow only one extra bounded retained signal: whether the last rejected near-miss still had a second blocker ahead after removing the weakest resident.
- 2026-03-26: test `RETAINED_FRONTIER_DEPTH_RETRY2_V1` first, then `RETAINED_FRONTIER_DEPTH_RETRY1_V1` as the only bounded escalation.
- 2026-03-26: treat this as the last bounded controller-local metadata test in this controller line and pivot away if it still ties at `+0.000x`.
