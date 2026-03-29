# Decisions

- 2026-03-26: use the Exp28/Exp29 broader validation fixtures as the controller study input set so the policy loop is judged on the same pages that already defined the fixed-stack envelope.
- 2026-03-26: start controller slots in RAW and admit them on access into the fixed routed format; this makes admission and re-entry cost visible instead of hiding it in a static start state.
- 2026-03-26: use one deterministic LRU compressed-set budget rather than adding a learned or retuned controller.
- 2026-03-26: compare only `RAW`, guarded spill14, checked spill16, and guarded spill16 because the question here is whether the fixed Exp29 winner survives controller stress, not whether another selector policy wins.
