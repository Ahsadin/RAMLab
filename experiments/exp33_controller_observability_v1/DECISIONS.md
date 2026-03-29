# Decisions

- 2026-03-26: keep the Exp30 long pools and traces unchanged so observability stays directly comparable to Exp31 and Exp32.
- 2026-03-26: reproduce the Exp32 `BYTE_GAIN_ADMISSION_V1` and `RISK_TIER_TIEBREAK_V1` baselines exactly before judging any new logging or candidate policy.
- 2026-03-26: log only currently exposed bounded metadata and one short local history snapshot; do not retune the selector or either page family.
- 2026-03-26: test only one new policy rule, `VISIBLE_HEADROOM_TIEBREAK_V1`, after the observability pass.
