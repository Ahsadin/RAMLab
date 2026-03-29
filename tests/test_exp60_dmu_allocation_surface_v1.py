from __future__ import annotations

import random
import unittest

from benchmarks.realworld import exp60_dmu_allocation_surface_v1 as exp60


class Exp60DmuAllocationSurfaceV1Test(unittest.TestCase):
    def test_dmu_size_class_rounds_to_64b_units(self) -> None:
        self.assertEqual(exp60._round_up_dmu_size_class(1), 64)
        self.assertEqual(exp60._round_up_dmu_size_class(64), 64)
        self.assertEqual(exp60._round_up_dmu_size_class(65), 128)
        self.assertEqual(exp60._round_up_dmu_size_class(513), 576)

    def test_dmu_packing_charges_tail_slack_per_size_class(self) -> None:
        packed_bytes, slack_bytes = exp60._dmu_pack_size_classes([512] * 9)

        self.assertEqual(packed_bytes, 8192)
        self.assertEqual(slack_bytes, 3584)

    def test_random_page_stays_raw_when_proxy_ratio_is_too_low(self) -> None:
        rng = random.Random(0)
        page_bytes = bytes(rng.getrandbits(8) for _ in range(4096))

        encoding = exp60.encode_dmu_proxy(page_bytes)

        self.assertIsNone(encoding)


if __name__ == "__main__":
    unittest.main()
