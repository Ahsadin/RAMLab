# Changelog

- 2026-03-29: clarified the public demo wording so it stays replay-specific, added an explicit hard-case non-win, and recorded that `frozen/` is canonical while `runtime/` stays local-only.
- 2026-03-29: fixed the replay metric display so frozen artifacts and fresh reruns both show a real capacity value instead of `NaNx`.
- 2026-03-28: created the Demo Validation v1 project folder and local web demo scaffold.
- 2026-03-28: added backend readers, run control, static UI, and API endpoints for proof viewing and reruns.
- 2026-03-28: added unit tests for parsing, allowlisting, hash checks, and run locking.
- 2026-03-28: added the `make demo-validation-v1` entrypoint and isolated runtime logs under `results/demo_validation_v1/runtime/`.
- 2026-03-28: fixed the live server repo-root lookup and moved the demo's accepted hash check to the final outside-reviewed scorecard snapshot under `results/exp72_outside_validation_intake_v1/`.
- 2026-03-28: replaced the proof-first dashboard flow with a real replay demo that shows the same workload under the same budget for RAW and RAMLab.
- 2026-03-28: added frozen replay artifacts for the three accepted workloads and derived honest easy, crossover, and hard preset budgets from those artifacts.
- 2026-03-28: rebuilt the UI around three screens: live comparison, timeline replay, and proof files.
- 2026-03-28: added local rerun status handling so the demo can rebuild a workload replay on the current machine without mixing that rerun into the frozen accepted artifacts.
- 2026-03-28: revised the RAW replay pressure model so the hard case no longer looks staged by failing on step 1.
- 2026-03-28: surfaced all supported workloads directly on the landing screen and moved quick proof actions above the fold on the proof screen.
- 2026-03-28: replaced the visible `Effective capacity proxy` label with plainer replay wording while keeping the underlying metric unchanged.
