# Decisions

- 2026-03-28: keep the demo inside RAMLab but isolate it under `projects/demo_validation_v1/` instead of mixing it into the research experiment folders.
- 2026-03-28: use Python standard library plus plain HTML/CSS/JS for v1 so the demo stays easy to inspect and hard to fake.
- 2026-03-28: replace the earlier proof dashboard direction with a real workload replay demo because the owner needs to see RAW and RAMLab behave side by side under the same budget.
- 2026-03-28: make the landing screen behavior-first. Proof files, logs, and reports stay on a separate proof screen instead of the first screen.
- 2026-03-28: use accepted frozen replay artifacts for the default experience and keep optional local reruns as a second mode so the owner can compare trusted saved behavior against this machine's own replay.
- 2026-03-28: ship 3 honest preset cases per workload: easy, crossover, and hard. This avoids a cherry-picked single demo budget.
- 2026-03-28: for demo trust, model RAW resident pressure as first-touch raw-page residency over the replay instead of assuming the whole raw pool is resident before step 1. This keeps the hard case honest without inventing a softer budget.
- 2026-03-28: surface all three workloads directly on the landing screen so the demo does not feel secretly tuned around one trace.
- 2026-03-28: keep scientific caution in the wording, but use plain labels like `Capacity estimate (replay)` instead of leading with `proxy`.
- 2026-03-29: keep `results/demo_validation_v1/frozen/` as the canonical public demo evidence and keep `results/demo_validation_v1/runtime/` local-only for fresh reruns.
