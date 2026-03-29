from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PriorWorkComparator:
    comparator_id: str
    tier: str
    claim_area: str
    comparison_method: str
    target_metric: str
    blocking_gap: str
    evidence_ref: str


MANDATORY_COMPARATORS: tuple[PriorWorkComparator, ...] = (
    PriorWorkComparator(
        comparator_id="LCP",
        tier="exact_compressed_memory",
        claim_area="deterministic_line_lookup_and_exact_main_memory_compression",
        comparison_method="proxy_adapter",
        target_metric="head_to_head_effective_capacity_and_materialization_cost",
        blocking_gap="No apples-to-apples benchmark row yet on the same pools for deterministic line lookup versus RAMLab's kept direct-update path.",
        evidence_ref="LCP (MICRO 2013) https://www.cs.toronto.edu/~pekhimenko/Papers/LCP.pdf",
    ),
    PriorWorkComparator(
        comparator_id="COMPRESSO",
        tier="exact_compressed_memory",
        claim_area="movement_cost_and_pragmatic_main_memory_compression",
        comparison_method="proxy_adapter",
        target_metric="head_to_head_bytes_touched_and_effective_capacity",
        blocking_gap="No direct movement-cost benchmark pack yet that shows RAMLab beats Compresso-style movement and metadata overhead on the same benchmark surface.",
        evidence_ref="Compresso (MICRO 2018) https://www2.cs.sfu.ca/~alaa/papers/micro18_compresso.pdf",
    ),
    PriorWorkComparator(
        comparator_id="DMU",
        tier="exact_compressed_memory",
        claim_area="allocation_interface_for_hardware_compressed_memory",
        comparison_method="paper_only",
        target_metric="allocation_variation_and_interface_plausibility",
        blocking_gap="RAMLab does not yet model the allocation interface or allocation-induced variance that DMU treats as first-order.",
        evidence_ref="Memory Allocation under Hardware Compression / DMU (MICRO 2024) https://people.cs.vt.edu/mlaghari/papers/dmu_micro_2024.pdf",
    ),
    PriorWorkComparator(
        comparator_id="DYLECT",
        tier="exact_compressed_memory",
        claim_area="translation_layer_for_hardware_compressed_memory",
        comparison_method="paper_only",
        target_metric="translation_cost_and_metadata_lookup_plausibility",
        blocking_gap="RAMLab does not yet model compressed-memory translation overheads or huge-page-like translation behavior, so DyLeCT remains an open system gap.",
        evidence_ref="DyLeCT (ISCA 2024) https://www.microsoft.com/en-us/research/publication/dylect-achieving-huge-page-like-translation-performance-for-hardware-compressed-memory/?lang=ja",
    ),
    PriorWorkComparator(
        comparator_id="ZIPSERV",
        tier="operator_aware",
        claim_area="fused_operator_execution_on_lossless_compressed_state",
        comparison_method="proxy_adapter",
        target_metric="operator_aware_bytes_touched_and_materialization_avoidance",
        blocking_gap="RAMLab has fused paths, but no literature-grade head-to-head operator benchmark pack yet against ZipServ-style fused execution claims.",
        evidence_ref="ZipServ (ASPLOS 2026 arXiv) https://arxiv.org/abs/2603.17435",
    ),
    PriorWorkComparator(
        comparator_id="BARYON",
        tier="operator_aware",
        claim_area="hybrid_memory_staging_with_compression_and_sub_blocking",
        comparison_method="paper_only",
        target_metric="hybrid_memory_staging_and_compressed_layout_management",
        blocking_gap="RAMLab does not yet compare against a staged hybrid-memory architecture with explicit compression-aware placement like Baryon.",
        evidence_ref="Baryon (HPCA 2023) https://people.iiis.tsinghua.edu.cn/~gaomy/pubs/baryon.hpca23.pdf",
    ),
    PriorWorkComparator(
        comparator_id="ZIPCXL",
        tier="operator_aware",
        claim_area="tiered_cxl_compression_architecture",
        comparison_method="paper_only",
        target_metric="tiered_bandwidth_latency_and_block_size_adaptation",
        blocking_gap="RAMLab does not yet model CXL-tier latency, adaptive block sizing, or tiered remote-memory behavior, so ZipCXL remains open.",
        evidence_ref="ZipCXL (MEMSYS 2025) https://www.memsys.io/wp-content/uploads/ninja-forms/5/ZipCXL_MEMSYS_2025_Camera_Ready-1.pdf",
    ),
    PriorWorkComparator(
        comparator_id="ARCHER",
        tier="operator_aware",
        claim_area="correlated_page_grouping_and_application_level_speedups",
        comparison_method="paper_only",
        target_metric="grouped_page_management_and_application_speedup_story",
        blocking_gap="RAMLab does not yet benchmark correlated-page grouping or application-level speedups of the kind Archer reports.",
        evidence_ref="Archer (FAST 2025) https://www.usenix.org/system/files/fast25-li.pdf",
    ),
)


MANDATORY_COMPARATOR_IDS = tuple(comparator.comparator_id for comparator in MANDATORY_COMPARATORS)
