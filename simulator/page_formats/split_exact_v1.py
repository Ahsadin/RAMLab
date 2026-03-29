from __future__ import annotations

from .base import CompressedPage, CompressionStats, PageFormat, WordUpdateOutcome
from .irregular_line_v1 import IrregularLineFormat
from .raw import RawFormat
from .structured_delta_v1 import StructuredDeltaFormat


STRUCTURED_FAMILY_LABELS = {"pointer-rich", "delta-friendly"}


class SplitExactPage(CompressedPage):
    def __init__(
        self,
        original: bytes,
        *,
        family_label: str,
        routed_format_name: str,
        page: object,
    ):
        super().__init__(original)
        self.family_label = family_label
        self.routed_format_name = routed_format_name
        self._page = page

    @property
    def active_format_name(self) -> str:
        if getattr(self._page, "is_promoted", False):
            return "RAW"
        return self.routed_format_name

    @property
    def is_promoted(self) -> bool:
        return self.active_format_name == "RAW"

    def read(self, offset: int, length: int) -> bytes:
        return self._page.read(offset, length)

    def write(self, offset: int, data: bytes) -> None:
        self._page.write(offset, data)

    def point_write_word(self, logical_index: int, value: int) -> WordUpdateOutcome:
        return self._page.point_write_word(logical_index, value)

    def point_increment_word(self, logical_index: int, delta: int) -> WordUpdateOutcome:
        return self._page.point_increment_word(logical_index, delta)

    def compare_and_swap_word(self, logical_index: int, expected: int, new_value: int) -> WordUpdateOutcome:
        return self._page.compare_and_swap_word(logical_index, expected, new_value)

    def stats(self) -> CompressionStats:
        underlying = self._page.stats()
        notes = dict(underlying.notes)
        notes.update(
            {
                "family_label": self.family_label,
                "routed_format": self.routed_format_name,
                "active_format": self.active_format_name,
            }
        )
        return CompressionStats(
            format_name="SPLIT_EXACT_V1",
            original_size=underlying.original_size,
            stored_size=underlying.stored_size,
            metadata_bytes=underlying.metadata_bytes,
            random_access_cost=underlying.random_access_cost,
            write_amplification=underlying.write_amplification,
            promoted_to_raw=self.is_promoted,
            notes=notes,
        )

    def decompress(self) -> bytes:
        return self._page.decompress()


class SplitExactFormat(PageFormat):
    name = "SPLIT_EXACT_V1"

    def __init__(self, family_label: str):
        self.family_label = family_label

    def _routed_format(self) -> tuple[str, PageFormat]:
        if self.family_label in STRUCTURED_FAMILY_LABELS:
            return "STRUCTURED_DELTA_V1", StructuredDeltaFormat()
        if self.family_label == "mixed-irregular":
            return "IRREGULAR_LINE_V1", IrregularLineFormat()
        return "RAW", RawFormat()

    def compress(self, page_bytes: bytes) -> SplitExactPage:
        routed_format_name, page_format = self._routed_format()
        page = page_format.compress(page_bytes)
        return SplitExactPage(
            page_bytes,
            family_label=self.family_label,
            routed_format_name=routed_format_name,
            page=page,
        )
