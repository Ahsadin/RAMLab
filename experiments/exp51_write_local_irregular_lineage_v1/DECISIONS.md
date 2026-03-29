# Decisions

- 2026-03-27: keep spill16 unchanged as the control path.
- 2026-03-27: target only spill14 with `IRREGULAR_LINE_V8_WRITE_LOCAL_SPILL14`.
- 2026-03-27: redesign choice is a bounded write-local tail mode inside the irregular page format, not a controller tweak and not an overlay.
- 2026-03-27: the new spill14 lineage is still not enough; next step should be `a broader operator-aware format redesign`.
