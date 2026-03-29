# Decisions

- 2026-03-26: stop the bounded controller-local retry line after Exp41 and pivot to bounded non-local frontier summaries.
- 2026-03-26: keep the fixed split stack unchanged so any change is attributable to the controller/stack interface only.
- 2026-03-26: use one tiny bounded reuse bucket in `FRONTIER_VALUE_DENSITY_V1` instead of introducing larger history state in Exp42.
