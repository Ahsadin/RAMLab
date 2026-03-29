PYTHON ?= python3
NAME ?= ramlab
DIST_DIR ?= dist

.PHONY: lint test benchmark report trace taxonomy realworld report-realworld operator-probes residency-policy mutation-gap requirements-ablation structured-family-v1 structured-family-v2 structured-family-v3 irregular-family-v1 irregular-family-v2 irregular-family-v3 irregular-boundary-v1 irregular-boundary-v2 irregular-boundary-v3 broader-validation-v1 stack-broader-v2 stack-broader-v3 split-architecture-v1 split-architecture-v2 split-policy-v1 selector-v1 selector-frontier selector-guard-v1 structured-guard-v1 selector-broader-validation collapse-envelope-refresh collapse-envelope-refresh-v2 controller-deployment-v1 controller-policy-v2 controller-policy-v3 controller-observability-v1 controller-short-history-v1 controller-margin-memory-v1 controller-preview-class-v1 controller-blocker-tier-v1 controller-blocker-signature-v1 controller-blocker-continuity-v1 controller-blocker-identity-v1 controller-frontier-depth-v1 stack-frontier-interface-v1 backing-compressed-working-set-v1 backing-direct-update-v1 bounded-exact-patch-overlay-v1 tier-b-fused-decode-op-v1 tier-b-rmw-preview-v1 tier-b-write-fused-commit-v1 tier-b-write-coverage-v1 write-aware-page-family-redesign-v1 write-local-irregular-lineage-v1 operator-aware-format-redesign-v1 operator-aware-tail-cost-reduction-v1 operator-aware-reserve-release-v1 operator-aware-family-redesign-v2 operator-aware-partial-commit-coverage-v1 exact-tier-head-to-head-v1 exp58-compresso-fidelity-v1 exp59-lcp-resolution-v1 exp60-dmu-allocation-surface-v1 exp61-dylect-translation-surface-v1 exp62-dmu-gap-targeted-redesign-v1 exp63-dmu-larger-family-redesign-v1 exp64-dmu-architecture-redesign-v1 exp65-zipserv-operator-surface-v1 exp66-baryon-hybrid-staging-surface-v1 exp67-zipcxl-tiered-cxl-surface-v1 exp68-archer-grouped-page-surface-v1 exp69-operator-aware-gap-targeted-redesign-v1 exp70-baryon-system-program-v1 literature-scorecard-v1 demo-validation-v1 hotset-service-v1-prepare-mini hotset-service-v1-prepare-benchmark hotset-service-v1-image hotset-service-v1-benchmark-mini hotset-service-v1-benchmark package clean

lint:
	$(PYTHON) -m compileall benchmarks simulator scripts tests projects

test:
	$(PYTHON) -m unittest discover -s tests -p "test_*.py"

benchmark:
	$(PYTHON) -m benchmarks.workload_runner.main

report:
	$(PYTHON) -m scripts.report

trace:
	$(PYTHON) -m benchmarks.realworld.collect --workload browser --source benchmarks/realworld/fixtures/browser_profile_export --run-id browser_fixture_run
	$(PYTHON) -m benchmarks.realworld.collect --workload ide --source benchmarks/realworld/fixtures/ide_workspace_export --run-id ide_fixture_run
	$(PYTHON) -m benchmarks.realworld.collect --workload pointer-heavy --source benchmarks/realworld/fixtures/pointer_heavy_export --run-id pointer_heavy_fixture_run
	$(PYTHON) -m benchmarks.realworld.collect --workload delta-heavy --source benchmarks/realworld/fixtures/delta_heavy_export --run-id delta_heavy_fixture_run

taxonomy:
	$(PYTHON) -m benchmarks.realworld.taxonomy --run browser_fixture_run --run ide_fixture_run --run pointer_heavy_fixture_run --run delta_heavy_fixture_run
	$(PYTHON) -m benchmarks.realworld.baseline_rerun --run browser_fixture_run --run ide_fixture_run --run pointer_heavy_fixture_run --run delta_heavy_fixture_run

realworld:
	$(PYTHON) -m benchmarks.realworld.demo

demo-validation-v1:
	$(PYTHON) projects/demo_validation_v1/04_execution/demo_app/server.py

hotset-service-v1-prepare-mini:
	$(PYTHON) projects/hotset_service_v1/04_execution/hotset_prepare.py --tier mini

hotset-service-v1-prepare-benchmark:
	$(PYTHON) projects/hotset_service_v1/04_execution/hotset_prepare.py --tier benchmark

hotset-service-v1-image:
	docker build -f projects/hotset_service_v1/04_execution/Dockerfile -t ramlab-hotset-service-v1:latest .

hotset-service-v1-benchmark-mini:
	$(PYTHON) projects/hotset_service_v1/04_execution/hotset_benchmark.py --tier mini --runner $${RUNNER:-docker}

hotset-service-v1-benchmark:
	$(PYTHON) projects/hotset_service_v1/04_execution/hotset_benchmark.py --tier benchmark --runner $${RUNNER:-docker}

report-realworld:
	$(PYTHON) -m scripts.report_realworld

operator-probes:
	$(PYTHON) -m benchmarks.realworld.operator_probes

residency-policy:
	$(PYTHON) -m benchmarks.realworld.residency_policy

mutation-gap:
	$(PYTHON) -m benchmarks.realworld.mutation_gap

requirements-ablation:
	$(PYTHON) -m benchmarks.realworld.requirements_ablation

structured-family-v1:
	$(PYTHON) -m benchmarks.realworld.structured_family_v1

irregular-family-v1:
	$(PYTHON) -m benchmarks.realworld.irregular_family_v1

irregular-family-v2:
	$(PYTHON) -m benchmarks.realworld.irregular_family_v2

irregular-family-v3:
	$(PYTHON) -m benchmarks.realworld.irregular_family_v3

irregular-boundary-v1:
	$(PYTHON) -m benchmarks.realworld.irregular_boundary_v1

irregular-boundary-v2:
	$(PYTHON) -m benchmarks.realworld.irregular_boundary_v2

irregular-boundary-v3:
	$(PYTHON) -m benchmarks.realworld.irregular_boundary_v3

broader-validation-v1:
	$(PYTHON) -m benchmarks.realworld.broader_validation_v1

stack-broader-v2:
	$(PYTHON) -m benchmarks.realworld.stack_broader_v2

stack-broader-v3:
	$(PYTHON) -m benchmarks.realworld.stack_broader_v3

split-architecture-v1:
	$(PYTHON) -m benchmarks.realworld.split_architecture_v1

split-architecture-v2:
	$(PYTHON) -m benchmarks.realworld.split_architecture_v2

split-policy-v1:
	$(PYTHON) -m benchmarks.realworld.split_policy_v1

selector-v1:
	$(PYTHON) -m benchmarks.realworld.selector_v1

selector-frontier:
	$(PYTHON) -m benchmarks.realworld.selector_frontier

selector-guard-v1:
	$(PYTHON) -m benchmarks.realworld.selector_guard_v1

structured-guard-v1:
	$(PYTHON) -m benchmarks.realworld.structured_guard_v1

selector-broader-validation:
	$(PYTHON) -m benchmarks.realworld.selector_broader_validation

collapse-envelope-refresh:
	$(PYTHON) -m benchmarks.realworld.collapse_envelope_refresh

collapse-envelope-refresh-v2:
	$(PYTHON) -m benchmarks.realworld.collapse_envelope_refresh_v2

structured-family-v2:
	$(PYTHON) -m benchmarks.realworld.structured_family_v2

structured-family-v3:
	$(PYTHON) -m benchmarks.realworld.structured_family_v3

controller-deployment-v1:
	$(PYTHON) -m benchmarks.realworld.controller_deployment_v1

controller-policy-v2:
	$(PYTHON) -m benchmarks.realworld.controller_policy_v2

controller-policy-v3:
	$(PYTHON) -m benchmarks.realworld.controller_policy_v3

controller-observability-v1:
	$(PYTHON) -m benchmarks.realworld.controller_observability_v1

controller-short-history-v1:
	$(PYTHON) -m benchmarks.realworld.controller_short_history_v1

controller-margin-memory-v1:
	$(PYTHON) -m benchmarks.realworld.controller_margin_memory_v1

controller-preview-class-v1:
	$(PYTHON) -m benchmarks.realworld.controller_preview_class_v1

controller-blocker-tier-v1:
	$(PYTHON) -m benchmarks.realworld.controller_blocker_tier_v1

controller-blocker-signature-v1:
	$(PYTHON) -m benchmarks.realworld.controller_blocker_signature_v1

controller-blocker-continuity-v1:
	$(PYTHON) -m benchmarks.realworld.controller_blocker_continuity_v1

controller-blocker-identity-v1:
	$(PYTHON) -m benchmarks.realworld.controller_blocker_identity_v1

controller-frontier-depth-v1:
	$(PYTHON) -m benchmarks.realworld.controller_frontier_depth_v1

stack-frontier-interface-v1:
	$(PYTHON) -m benchmarks.realworld.stack_frontier_interface_v1

backing-compressed-working-set-v1:
	$(PYTHON) -m benchmarks.realworld.backing_compressed_working_set_v1

backing-direct-update-v1:
	$(PYTHON) -m benchmarks.realworld.backing_direct_update_v1

bounded-exact-patch-overlay-v1:
	$(PYTHON) -m benchmarks.realworld.bounded_exact_patch_overlay_v1

tier-b-fused-decode-op-v1:
	$(PYTHON) -m benchmarks.realworld.tier_b_fused_decode_op_v1

tier-b-rmw-preview-v1:
	$(PYTHON) -m benchmarks.realworld.tier_b_rmw_preview_v1

tier-b-write-fused-commit-v1:
	$(PYTHON) -m benchmarks.realworld.tier_b_write_fused_commit_v1

tier-b-write-coverage-v1:
	$(PYTHON) -m benchmarks.realworld.tier_b_write_coverage_v1

write-aware-page-family-redesign-v1:
	$(PYTHON) -m benchmarks.realworld.write_aware_page_family_redesign_v1

write-local-irregular-lineage-v1:
	$(PYTHON) -m benchmarks.realworld.write_local_irregular_lineage_v1

operator-aware-format-redesign-v1:
	$(PYTHON) -m benchmarks.realworld.operator_aware_format_redesign_v1

operator-aware-tail-cost-reduction-v1:
	$(PYTHON) -m benchmarks.realworld.operator_aware_tail_cost_reduction_v1

operator-aware-reserve-release-v1:
	$(PYTHON) -m benchmarks.realworld.operator_aware_reserve_release_v1

operator-aware-family-redesign-v2:
	$(PYTHON) -m benchmarks.realworld.operator_aware_family_redesign_v2

operator-aware-partial-commit-coverage-v1:
	$(PYTHON) -m benchmarks.realworld.operator_aware_partial_commit_coverage_v1

exact-tier-head-to-head-v1:
	$(PYTHON) -m benchmarks.realworld.exact_tier_head_to_head_v1

exp58-compresso-fidelity-v1:
	$(PYTHON) -m benchmarks.realworld.exp58_compresso_fidelity_v1

exp59-lcp-resolution-v1:
	$(PYTHON) -m benchmarks.realworld.exp59_lcp_resolution_v1

exp60-dmu-allocation-surface-v1:
	$(PYTHON) -m benchmarks.realworld.exp60_dmu_allocation_surface_v1

exp61-dylect-translation-surface-v1:
	$(PYTHON) -m benchmarks.realworld.exp61_dylect_translation_surface_v1

exp62-dmu-gap-targeted-redesign-v1:
	$(PYTHON) -m benchmarks.realworld.exp62_dmu_gap_targeted_redesign_v1

exp63-dmu-larger-family-redesign-v1:
	$(PYTHON) -m benchmarks.realworld.exp63_dmu_larger_family_redesign_v1

exp64-dmu-architecture-redesign-v1:
	$(PYTHON) -m benchmarks.realworld.exp64_dmu_architecture_redesign_v1

exp65-zipserv-operator-surface-v1:
	$(PYTHON) -m benchmarks.realworld.exp65_zipserv_operator_surface_v1

exp66-baryon-hybrid-staging-surface-v1:
	$(PYTHON) -m benchmarks.realworld.exp66_baryon_hybrid_staging_surface_v1

exp67-zipcxl-tiered-cxl-surface-v1:
	$(PYTHON) -m benchmarks.realworld.exp67_zipcxl_tiered_cxl_surface_v1

exp68-archer-grouped-page-surface-v1:
	$(PYTHON) -m benchmarks.realworld.exp68_archer_grouped_page_surface_v1

exp69-operator-aware-gap-targeted-redesign-v1:
	$(PYTHON) -m benchmarks.realworld.exp69_operator_aware_gap_targeted_redesign_v1

exp70-baryon-system-program-v1:
	$(PYTHON) -m benchmarks.realworld.exp70_baryon_system_program_v1

literature-scorecard-v1:
	$(PYTHON) -m benchmarks.realworld.literature_scorecard_v1

package:
	mkdir -p $(DIST_DIR)
	tar -czf $(DIST_DIR)/$(NAME).tar.gz 		--exclude $(DIST_DIR) 		--exclude __pycache__ 		--exclude .pytest_cache 		.
	zip -qr $(DIST_DIR)/$(NAME).zip . -x "$(DIST_DIR)/*" "*/__pycache__/*" "*.pyc" ".pytest_cache/*"

clean:
	rm -rf __pycache__ .pytest_cache $(DIST_DIR)
	find . -type d -name "__pycache__" -prune -exec rm -rf {} +
