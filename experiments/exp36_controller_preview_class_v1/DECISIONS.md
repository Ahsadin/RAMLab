# Decisions

- 2026-03-26: keep the Exp30 long pools and traces unchanged so the preview-class policy effect stays directly comparable to Exp35.
- 2026-03-26: reproduce `BYTE_GAIN_ADMISSION_V1`, `RETAINED_MARGIN_RETRY2_V1`, and `RETAINED_MARGIN_RETRY1_V1` exactly before judging any retained-preview-class rule.
- 2026-03-26: allow only one extra bounded retained signal: whether the last rejected near-miss was a spill16-only preview-success case or a generic byte-margin miss.
- 2026-03-26: test `RETAINED_PREVIEW_CLASS_RETRY2_V1` first, then `RETAINED_PREVIEW_CLASS_RETRY1_V1` as the only bounded escalation.
