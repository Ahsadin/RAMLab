from __future__ import annotations

import math
import unittest

from simulator.page_formats.raw import RawFormat

from benchmarks.realworld import exp61_dylect_translation_surface_v1 as exp61


class Exp61DylectTranslationSurfaceV1Test(unittest.TestCase):
    def test_translation_metadata_overhead_matches_bit_budgets(self) -> None:
        page_count = 72

        overhead = exp61._translation_metadata_overhead_bytes(page_count)

        self.assertEqual(
            overhead,
            (page_count * exp61.DYLECT_LONG_CTE_BYTES)
            + math.ceil(page_count * exp61.DYLECT_SHORT_CTE_BITS / 8)
            + math.ceil(page_count * exp61.DYLECT_ACCESS_COUNTER_BITS / 8),
        )

    def test_ml0_translation_cache_reuses_pre_gathered_block(self) -> None:
        cache = exp61.DylectTranslationCache(exp61.DYLECT_TRANSLATION_CACHE_BYTES)

        first_access = cache.access(page_ordinal=0, translation_level=exp61.DYLECT_ML0)
        second_access_same_pre_gathered_block = cache.access(
            page_ordinal=1,
            translation_level=exp61.DYLECT_ML0,
        )

        self.assertEqual(first_access, 128)
        self.assertEqual(second_access_same_pre_gathered_block, 0)

    def test_ml0_to_ml1_transition_counts_two_table_updates(self) -> None:
        state = exp61.DylectWorkingSetPageState(
            slot_id="slot0",
            raw_size_bytes=4096,
            backing_format="RAW",
            backing_page=RawFormat().compress(bytes(4096)),
            routed_family_label="RAW",
            routed_format_name="RAW",
            page_ordinal=0,
            translation_level=exp61.DYLECT_ML0,
        )
        ml0_members = {0: {"slot0"}}

        outcome = exp61._translation_change_outcome(
            state,
            target_level=exp61.DYLECT_ML1,
            ml0_members_by_group=ml0_members,
            group_count=1,
        )

        self.assertTrue(outcome.success)
        self.assertEqual(outcome.bytes_touched_proxy, 128)
        self.assertEqual(state.translation_update_count, 2)
        self.assertEqual(state.translation_level, exp61.DYLECT_ML1)
        self.assertEqual(ml0_members[0], set())


if __name__ == "__main__":
    unittest.main()
