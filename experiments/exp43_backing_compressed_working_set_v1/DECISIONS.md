# Decisions

- 2026-03-26: Treat Exp41 as the end of the controller-local retry line and pivot to a deployment-model study.
- 2026-03-26: Keep the Exp29 winner stack fixed and change only the controller/stack interface.
- 2026-03-26: Use compressed backing plus a bounded RAW hot window instead of dropping evicted pages straight back to RAW controller state.
- 2026-03-26: Keep `BACKING_COMPRESSED_WORKING_SET_V1` as the new main RAM-relief baseline for the next experiment.
