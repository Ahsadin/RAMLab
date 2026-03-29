# Experiment 4 Operator Probes

## Status
Implemented exact-only whole-representation, selective-read, actual selective-update, trace-shaped repeated-update, and mixed read/write residency probes as of 2026-03-24.

## Hypothesis
Some `pointer-rich` and `delta-friendly` pages may support exact 64-bit operators on `BASE_DELTA` or `FIXED_SIZE_LINE` with lower bytes touched than RAW full-page materialization, may support exact point-selective or early-stop access with lower bytes touched than whole compressed scans, and may support bounded exact selective updates without RAW promotion in at least some cases. If that is real progress toward RAM-like behavior, at least one format should also survive trace-shaped repeated update streams and interleaved mixed read/write traces while staying compressed long enough to matter. The adversarial mixed irregular page should weaken or break at least one direct path.

## Design
- Use saved pages from `pointer_heavy_fixture_run`, `delta_heavy_fixture_run`, and `mixed_irregular_fixture_run`.
- Probe `BASE_DELTA` and `FIXED_SIZE_LINE` because Experiment 3 identified them as the strongest exact line-oriented baselines for the structured families.
- Compare Tier A direct-on-compressed and Tier B fused decode+op against RAW full-materialization ground truth.
- Keep the original whole-representation operator set: equality scan, inclusive range compare, and modular sum over 64-bit words.
- Add selective probes:
  - `equality_scan_first_match`: return the first matching logical word index or no-match
  - `range_compare_count`: count words where `word <= threshold` under unsigned 64-bit comparison
  - `point_read_word`: return the word at one logical index
- Use required case splits for selective probing:
  - equality: beginning match, middle match, end match, no match
  - point read: first, middle, last, fixed pseudo-random index `137 mod word_count`
- Add selective updates over 64-bit words:
  - `point_write_word`: replace the logical word with an unsigned 64-bit value
  - `point_increment_word`: add an unsigned 64-bit delta modulo `2^64`
  - `compare_and_swap_word`: replace only if the current logical word matches `expected`
- Execute the update through the page object itself instead of only through a structural feasibility estimate.
- For updates, probe:
  - first, middle, last, and fixed pseudo-random logical word indices
  - `no_op_update`, `small_in_range_update`, `boundary_crossing_update`, and `structure_shift_update`
- For update reporting, separate:
  - earlier structural direct-update estimate
  - actual bounded compressed write end to end
  - recompress without RAW promotion
  - promote to RAW
- Add deterministic trace-shaped repeated-update patterns:
  - `append_hot_region`
  - `pointer_churn_hotset`
  - `mixed_hot_cold`
  - `bursty_local_then_scattered`
- Probe each pattern at:
  - `8` updates
  - `32` updates
  - `128` updates
  - or stop earlier when the compressed state collapses
- Build mixed traces from the same anchors by interleaving:
  - `point_read_word`
  - `equality_scan_first_match`
  - `point_write_word`
  - `point_increment_word`
  - `compare_and_swap_word`
- Compare three mixed-trace baselines:
  - `ALWAYS_RAW`
  - `PROMOTE_ON_INVALIDATE`
  - `CURRENT_ADAPTIVE`

## Metrics
- Tier A possible
- Tier B possible
- bytes touched proxy
- metadata access bytes proxy
- decode work proxy
- read latency proxy
- correctness against RAW
- bytes reduction versus full compressed scan for selective operators
- write amplification proxy for selective updates
- support against the original RAM idea: `strongly`, `weakly`, `not_at_all`
- stayed-compressed survival rate across repeated updates
- collapse step
- stability frontier across the checked-in corpus
- mixed-trace compressed lifetime before RAW promotion
- mixed-trace reads and writes served while still compressed
- practical compressed-residency ranking

## Failure modes
- one or both exact formats still need effective RAW fallback for useful operators
- exact results do not match RAW
- bytes touched do not improve versus RAW
- selective probes still act like effective full compressed scans
- selective updates only survive by full-page recompress or RAW promotion
- trace-shaped repeated streams collapse too early to support RAM-like repeated use
- mixed read/write traces promote too quickly for compressed residency to matter for RAM relief
- wins only appear on one toy page and do not repeat across the checked-in corpus

## Exit criteria
- machine-readable outputs exist under `results/exp04_operator_probes/`
- short report recorded in this directory
- operator semantics and proxy definitions are written down clearly
- negative results are recorded if no operator beats RAW
- negative results are recorded if useful updates still collapse to recompress or RAW

## Artifacts
- `results/exp04_operator_probes/probe_config.json`
- `results/exp04_operator_probes/operator_probe_corpus.csv`
- `results/exp04_operator_probes/operator_probe_results.csv`
- `results/exp04_operator_probes/operator_probe_summary.csv`
- `results/exp04_operator_probes/operator_probe_comparison.csv`
- `results/exp04_operator_probes/operator_probe_selective_results.csv`
- `results/exp04_operator_probes/operator_probe_selective_summary.csv`
- `results/exp04_operator_probes/operator_probe_update_results.csv`
- `results/exp04_operator_probes/operator_probe_update_summary.csv`
- `results/exp04_operator_probes/operator_probe_update_sequence_results.csv`
- `results/exp04_operator_probes/operator_probe_update_sequence_summary.csv`
- `results/exp04_operator_probes/operator_probe_stability_frontier.csv`
- `results/exp04_operator_probes/operator_probe_mixed_trace_results.csv`
- `results/exp04_operator_probes/operator_probe_mixed_trace_summary.csv`
- `results/exp04_operator_probes/operator_probe_compressed_residency_summary.csv`
- `results/exp04_operator_probes/operator_probe_report.md`
- `experiments/exp04_operator_probes/REPORT_2026-03-24.md`

## Commands

```bash
make realworld
make operator-probes
```

## Report location
- `experiments/exp04_operator_probes/REPORT_2026-03-24.md`
