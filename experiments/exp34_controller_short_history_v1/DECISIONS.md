# Decisions

- 2026-03-26: keep the Exp30 long pools and traces unchanged so the short-history policy effect stays directly comparable to Exp31 through Exp33.
- 2026-03-26: reproduce the Exp33 `BYTE_GAIN_ADMISSION_V1`, `RISK_TIER_TIEBREAK_V1`, and `VISIBLE_HEADROOM_TIEBREAK_V1` baselines exactly before judging any retained-signal rule.
- 2026-03-26: allow only controller-local retained signal: last positive headroom snapshot, last eviction cause, and one-step or two-step rejected re-entry count.
- 2026-03-26: test `RETAINED_HEADROOM_RETRY2_V1` first, then `RETAINED_HEADROOM_RETRY1_V1` as the only bounded escalation.
