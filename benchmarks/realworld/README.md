# Real-world Benchmarks

This directory contains the lightweight real-byte collection and taxonomy pipeline for Experiment 2 and Experiment 3.

Current first-pass workloads:
- browser-profile export
- IDE workspace export
- pointer-heavy export
- delta-heavy export
- mixed-irregular export for operator probes

Fixture source directories live under `benchmarks/realworld/fixtures/`.

The collection mode stays conservative:
- source files are read as bytes and split into 4096-byte pages
- final partial pages are zero-padded
- events are modeled deterministically from file roles, not captured from live process memory

The checked-in pointer-heavy and delta-heavy fixtures exist to test whether the taxonomy can separate those two families on a reproducible corpus without redesigning the whole label set.

The checked-in mixed-irregular fixture exists for Experiment 4 only. It is an exact adversarial operator corpus, not a taxonomy change.

Useful commands:

```bash
make trace
make taxonomy
make realworld
make report-realworld
make operator-probes
make residency-policy
make mutation-gap
make requirements-ablation
make structured-family-v1
make irregular-family-v1
make irregular-family-v2
make split-architecture-v1
make split-architecture-v2
make split-policy-v1
make selector-v1
make selector-frontier
make selector-guard-v1
make structured-guard-v1
make selector-broader-validation
make collapse-envelope-refresh
make structured-family-v2
```

Experiment 4 now emits two operator result families under `results/exp04_operator_probes/`:
- whole-representation probe outputs for Tier A / Tier B comparison
- selective probe outputs for early-stop and point-selective access

Experiment 4 also now emits selective update outputs under `results/exp04_operator_probes/`:
- `operator_probe_update_results.csv`
- `operator_probe_update_summary.csv`
- `operator_probe_update_sequence_results.csv`
- `operator_probe_update_sequence_summary.csv`
- `operator_probe_stability_frontier.csv`

Experiment 4 now also emits mixed read/write residency outputs under `results/exp04_operator_probes/`:
- `operator_probe_mixed_trace_results.csv`
- `operator_probe_mixed_trace_summary.csv`
- `operator_probe_compressed_residency_summary.csv`

Experiment 5 emits workload-level residency-policy outputs under `results/exp05_residency_policy/`:
- `policy_config.json`
- `residency_policy_results.csv`
- `residency_policy_comparison.csv`
- `residency_policy_report.md`

Experiment 6 emits mutation-gap outputs under `results/exp06_mutation_gap/`:
- `mutation_gap_config.json`
- `mutation_gap_update_rows.csv`
- `mutation_gap_update_summary.csv`
- `mutation_gap_residency_rows.csv`
- `mutation_gap_residency_summary.csv`
- `mutation_gap_family_synthesis.csv`
- `mutation_gap_report.md`

Experiment 7 emits requirements-ablation outputs under `results/exp07_requirements_ablation/`:
- `requirements_ablation_config.json`
- `requirements_ablation_requirement_rows.csv`
- `requirements_ablation_update_rows.csv`
- `requirements_ablation_update_summary.csv`
- `requirements_ablation_residency_rows.csv`
- `requirements_ablation_residency_summary.csv`
- `requirements_ablation_pool_comparison.csv`
- `requirements_ablation_report.md`

Experiment 8 emits the first exact structured-family prototype outputs under `results/exp08_structured_family_v1/`:
- `structured_family_v1_config.json`
- `structured_family_v1_update_rows.csv`
- `structured_family_v1_update_summary.csv`
- `structured_family_v1_mixed_trace_rows.csv`
- `structured_family_v1_mixed_trace_summary.csv`
- `structured_family_v1_pool_slot_rows.csv`
- `structured_family_v1_pool_summary.csv`
- `structured_family_v1_report.md`

Experiment 9 emits the first exact irregular-family prototype outputs under `results/exp09_irregular_family_v1/`:
- `irregular_family_v1_config.json`
- `irregular_family_v1_update_rows.csv`
- `irregular_family_v1_update_summary.csv`
- `irregular_family_v1_mixed_trace_rows.csv`
- `irregular_family_v1_mixed_trace_summary.csv`
- `irregular_family_v1_pool_slot_rows.csv`
- `irregular_family_v1_pool_summary.csv`
- `irregular_family_v1_report.md`

Experiment 10 emits the first split exact architecture study outputs under `results/exp10_split_architecture_v1/`:
- `split_architecture_v1_config.json`
- `split_architecture_v1_mixed_trace_rows.csv`
- `split_architecture_v1_mixed_trace_summary.csv`
- `split_architecture_v1_pool_slot_rows.csv`
- `split_architecture_v1_pool_summary.csv`
- `split_architecture_v1_policy_comparison.csv`
- `split_architecture_v1_report.md`

Experiment 11 emits the first controller-level split-family maintenance study outputs under `results/exp11_split_policy_v1/`:
- `split_policy_v1_config.json`
- `split_policy_v1_policy_rows.csv`
- `split_policy_v1_pool_comparison.csv`
- `split_policy_v1_split_reference_failures.csv`
- `split_policy_v1_report.md`

Experiment 12 emits the first checked-label-free split selector study outputs under `results/exp12_selector_v1/`:
- `selector_v1_config.json`
- `selector_v1_page_rows.csv`
- `selector_v1_family_summary.csv`
- `selector_v1_mistake_breakdown.csv`
- `selector_v1_abstain_summary.csv`
- `selector_v1_pool_slot_rows.csv`
- `selector_v1_policy_rows.csv`
- `selector_v1_pool_comparison.csv`
- `selector_v1_report.md`

Experiment 13 emits the first selector robustness and abstain-frontier study outputs under `results/exp13_selector_frontier/`:
- `selector_frontier_config.json`
- `selector_frontier_variant_summary.csv`
- `selector_frontier_checked_page_rows.csv`
- `selector_frontier_mistake_breakdown.csv`
- `selector_frontier_pool_rows.csv`
- `selector_frontier_off_target_rows.csv`
- `selector_frontier_off_target_summary.csv`
- `selector_frontier_report.md`

Experiment 14 emits the first selector-guard study outputs under `results/exp14_selector_guard_v1/`:
- `selector_guard_v1_config.json`
- `selector_guard_v1_variant_summary.csv`
- `selector_guard_v1_checked_page_rows.csv`
- `selector_guard_v1_pool_rows.csv`
- `selector_guard_v1_off_target_rows.csv`
- `selector_guard_v1_off_target_summary.csv`
- `selector_guard_v1_report.md`

Experiment 15 emits the first structured-route guard study outputs under `results/exp15_structured_guard_v1/`:
- `structured_guard_v1_config.json`
- `structured_guard_v1_variant_summary.csv`
- `structured_guard_v1_checked_page_rows.csv`
- `structured_guard_v1_pool_rows.csv`
- `structured_guard_v1_off_target_rows.csv`
- `structured_guard_v1_off_target_summary.csv`
- `structured_guard_v1_report.md`

Experiment 16 emits the first broader selector validation outputs under `results/exp16_selector_broader_validation/`:
- `selector_broader_validation_config.json`
- `selector_broader_validation_variant_summary.csv`
- `selector_broader_validation_checked_page_rows.csv`
- `selector_broader_validation_pool_rows.csv`
- `selector_broader_validation_off_target_rows.csv`
- `selector_broader_validation_off_target_summary.csv`
- `selector_broader_validation_report.md`

Experiment 5 stays conservative:
- it reuses the checked-in mixed trace patterns instead of claiming live runtime traces
- it compares workload-level page-pool policies, not new page formats
- it treats the oracle policy as non-deployable and uses it only as a headroom bound
- it defines effective capacity relief from time-weighted compressed bytes resident, not from one-shot compression ratios alone
- it reports when the practical family-aware policy reduces bytes touched or write amplification without actually improving compressed residency enough to matter

Experiment 6 stays conservative too:
- it does not invent a new format; it only attributes collapse causes in the current exact paths
- it treats bounded headroom as analysis only, not as a claimed implementation
- it separates format-level causes from policy-level causes so the next stage does not chase the wrong bottleneck

Experiment 7 stays conservative in the same way:
- it does not define a new syntax or claim a hardware-ready family
- it sizes what-if aids directly from Exp6 instead of inventing new bounds
- it treats the results as a bounded representability study, not proof that the future format already exists

Experiment 8 stays conservative too:
- it implements only the structured exact family and leaves irregular pages on the existing baselines or RAW fallback
- it keeps the Exp7 measured bounds exact: one `8`-byte absolute exception and one `+6`-byte wider local delta slot
- it reuses the checked update sequences, mixed traces, and page-pool mixes instead of claiming live runtime behavior

Experiment 9 stays conservative in the same way:
- it implements only the irregular exact family and does not redesign the structured family
- it keeps the new bound exact: one spill/slack line capped at `+24` bytes
- it stays close to the fixed-line reference family instead of inventing a large new syntax
- it treats the split-family result as bounded evidence for RAM-relief usefulness, not as proof of a universal compressed-RAM replacement

Experiment 10 stays conservative too:
- it does not invent a new page format family beyond the two existing exact prototypes
- it uses only the current checked page-family labels and does not claim a deployable live classifier
- it treats the policy comparison as a comparison against the older checked exact family set, not as a universal oracle claim

Experiment 11 stays conservative in the same way:
- it does not invent a new page format or a new classifier
- it routes once from the checked family label and then allows only in-family adaptive maintenance before RAW fallback
- it treats the controller study as evidence that split-family gains survive inside the policy framework, not as proof of a deployable controller

Experiment 12 stays conservative too:
- it does not invent a learned model or a new page format
- it uses only existing checked content features and keeps checked family labels strictly as evaluation ground truth
- it treats selector success on the tiny checked corpus as narrow evidence, not as proof of a general live classifier

Experiment 13 stays conservative in the same way:
- it keeps the same selector feature set and only sweeps bounded threshold changes
- it separates the six checked split-family pages from the broader browser and IDE off-target pages
- it treats off-target abstain analysis as evidence about selector margin, not as proof of a deployable global selector

Experiment 14 stays conservative too:
- it keeps all Exp12 and Exp13 selector thresholds fixed and adds only one bounded guard
- it reuses an already-collected page-summary feature instead of inventing a new model or new page format
- it treats the broader browser and IDE pages only as off-target protection evidence, not as proof of a deployable broad classifier

Experiment 15 stays conservative in the same way:
- it keeps the Exp14 irregular guard fixed and adds only one bounded guard to the structured delta route
- it reuses the same already-collected page-summary feature instead of inventing a new model or new page format
- it treats the broader browser and IDE pages only as off-target protection evidence, not as proof of a deployable broad classifier

Experiment 16 stays conservative too:
- it keeps the Exp15 selector rules fixed instead of tuning them again
- it uses only existing browser, IDE, pointer-heavy, delta-heavy, and mixed-irregular pages already in the corpus
- it treats broader validation as evidence about selector robustness on the current corpus, not as proof of broad real-world generalization

Experiment 17 emits the collapse-envelope refresh outputs under `results/exp17_collapse_envelope_refresh/`:
- `collapse_envelope_refresh_config.json`
- `collapse_envelope_refresh_update_rows.csv`
- `collapse_envelope_refresh_update_summary.csv`
- `collapse_envelope_refresh_mixed_trace_rows.csv`
- `collapse_envelope_refresh_mixed_trace_summary.csv`
- `collapse_envelope_refresh_pool_reference.csv`
- `collapse_envelope_refresh_family_synthesis.csv`
- `collapse_envelope_refresh_report.md`

Experiment 17 stays conservative too:
- it keeps the Exp15 guarded selector fixed and does not retune routing rules
- it treats the checked guarded split only as a reference stack, not as proof of broad deployability
- it attributes remaining collapses to bounded format pressure instead of claiming a new format already exists

Experiment 18 emits the first structured-family v2 outputs under `results/exp18_structured_family_v2/`:
- `structured_family_v2_config.json`
- `structured_family_v2_update_rows.csv`
- `structured_family_v2_update_summary.csv`
- `structured_family_v2_mixed_trace_rows.csv`
- `structured_family_v2_mixed_trace_summary.csv`
- `structured_family_v2_pool_slot_rows.csv`
- `structured_family_v2_pool_summary.csv`
- `structured_family_v2_pool_comparison.csv`
- `structured_family_v2_report.md`

Experiment 18 stays conservative too:
- it keeps the Exp15 guarded selector fixed and changes only the structured family bound
- it adds exactly one extra bounded wide local delta slot instead of redesigning the family
- it treats the result as evidence about the structured collapse envelope, not as proof of a deployable compressed-RAM controller

Experiment 19 emits the first irregular-family v2 outputs under `results/exp19_irregular_family_v2/`:
- `irregular_family_v2_config.json`
- `irregular_family_v2_update_rows.csv`
- `irregular_family_v2_update_summary.csv`
- `irregular_family_v2_mixed_trace_rows.csv`
- `irregular_family_v2_mixed_trace_summary.csv`
- `irregular_family_v2_pool_slot_rows.csv`
- `irregular_family_v2_pool_summary.csv`
- `irregular_family_v2_pool_comparison.csv`
- `irregular_family_v2_report.md`

Experiment 19 stays conservative too:
- it keeps the Exp15 guarded selector fixed and keeps the structured family at `STRUCTURED_DELTA_V2`
- it adds exactly one extra bounded spill line instead of redesigning the irregular family
- it treats the result as evidence about the irregular collapse envelope, not as proof of a deployable compressed-RAM controller

Experiment 20 emits the refreshed split exact architecture outputs under `results/exp20_split_architecture_v2/`:
- `split_architecture_v2_config.json`
- `split_architecture_v2_update_rows.csv`
- `split_architecture_v2_update_summary.csv`
- `split_architecture_v2_mixed_trace_rows.csv`
- `split_architecture_v2_mixed_trace_summary.csv`
- `split_architecture_v2_pool_slot_rows.csv`
- `split_architecture_v2_pool_summary.csv`
- `split_architecture_v2_pool_comparison.csv`
- `split_architecture_v2_report.md`

Experiment 20 stays conservative too:
- it does not invent a new page format or a new selector
- it reuses the current `STRUCTURED_DELTA_V2` and `IRREGULAR_LINE_V2` routing logic exactly as already benchmarked in the family studies
- it treats the result as a dedicated split-architecture readout, not as proof of broad deployability

Experiment 21 emits the refreshed collapse-envelope outputs under `results/exp21_collapse_envelope_refresh_v2/`:
- `collapse_envelope_refresh_v2_config.json`
- `collapse_envelope_refresh_v2_update_rows.csv`
- `collapse_envelope_refresh_v2_update_summary.csv`
- `collapse_envelope_refresh_v2_mixed_trace_rows.csv`
- `collapse_envelope_refresh_v2_mixed_trace_summary.csv`
- `collapse_envelope_refresh_v2_pool_reference.csv`
- `collapse_envelope_refresh_v2_family_synthesis.csv`
- `collapse_envelope_refresh_v2_report.md`

Experiment 21 stays conservative too:
- it keeps the current guarded selector fixed instead of retuning thresholds again
- it keeps `STRUCTURED_DELTA_V2` and `IRREGULAR_LINE_V2` fixed instead of inventing another format during the attribution step
- it treats the refreshed guarded split only as the current best checked exact stack, not as proof that architecture work can stop

These update probes stay conservative:
- they compare against RAW read-back correctness
- they distinguish the earlier structural direct-update estimate from the actual end-to-end page-object update path
- they record RAW promotion explicitly when the checked format can no longer hold the updated page safely
- they now use deterministic trace-shaped repeated-update streams with `8`, `32`, and `128`-update escalation
- they include a stability-frontier view so isolated one-off wins do not get mistaken for RAM-like behavior
- the mixed traces compare three baselines:
  - `ALWAYS_RAW`
  - `PROMOTE_ON_INVALIDATE`
  - `CURRENT_ADAPTIVE`
- the mixed-trace residency summary treats a run as "long enough to matter" only when exact read/write correctness holds, at least half the operations happen before RAW promotion, compressed lifetime reaches at least `32` operations, and at least `8` writes land before promotion
