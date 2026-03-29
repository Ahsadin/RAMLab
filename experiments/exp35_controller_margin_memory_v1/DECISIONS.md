# Decisions

- 2026-03-26: keep the Exp30 long pools and traces unchanged so the margin-memory policy effect stays directly comparable to Exp34.
- 2026-03-26: reproduce `BYTE_GAIN_ADMISSION_V1`, `RETAINED_HEADROOM_RETRY2_V1`, and `RETAINED_HEADROOM_RETRY1_V1` exactly before judging any retained-margin rule.
- 2026-03-26: allow only one extra bounded retained signal: the last rejected signed preview byte-margin snapshot.
- 2026-03-26: test `RETAINED_MARGIN_RETRY2_V1` first, then `RETAINED_MARGIN_RETRY1_V1` as the only bounded escalation.
