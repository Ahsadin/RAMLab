from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict


@dataclass
class CompressionStats:
    format_name: str
    original_size: int
    stored_size: int
    metadata_bytes: int = 0
    random_access_cost: int = 0
    write_amplification: int = 0
    promoted_to_raw: bool = False
    notes: Dict[str, int | float | str] = field(default_factory=dict)

    @property
    def compression_ratio(self) -> float:
        if self.stored_size == 0:
            return float("inf")
        return self.original_size / self.stored_size

    @property
    def metadata_overhead(self) -> float:
        if self.stored_size == 0:
            return 0.0
        return self.metadata_bytes / self.stored_size


@dataclass
class WordUpdateOutcome:
    path: str
    changed: bool
    read_back_word: int
    bytes_touched: int
    metadata_bytes: int
    decode_work: int
    write_amplification: int
    compare_and_swap_success: bool | None = None


def validate_slice(size: int, offset: int, length: int) -> None:
    if offset < 0 or length < 0:
        raise ValueError("offset and length must be non-negative")
    if offset > size or offset + length > size:
        raise ValueError("requested range is outside the page")


def replace_range(page_bytes: bytes, offset: int, data: bytes) -> bytes:
    updated = bytearray(page_bytes)
    updated[offset: offset + len(data)] = data
    return bytes(updated)


class CompressedPage(ABC):
    def __init__(self, original: bytes):
        self._original_size = len(original)

    @abstractmethod
    def read(self, offset: int, length: int) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def write(self, offset: int, data: bytes) -> None:
        raise NotImplementedError

    @abstractmethod
    def stats(self) -> CompressionStats:
        raise NotImplementedError

    @abstractmethod
    def decompress(self) -> bytes:
        raise NotImplementedError


class PageFormat(ABC):
    name: str

    @abstractmethod
    def compress(self, page_bytes: bytes) -> CompressedPage:
        raise NotImplementedError


class PromotablePage(CompressedPage, ABC):
    def __init__(self, original: bytes, format_name: str):
        super().__init__(original)
        self._format_name = format_name
        self._promoted_data: bytearray | None = None
        self._write_amplification = 0

    @property
    def is_promoted(self) -> bool:
        return self._promoted_data is not None

    def _record_write_amplification(self, rewritten_bytes: int) -> None:
        self._write_amplification += max(0, rewritten_bytes)

    def _promote_to_raw(self, page_bytes: bytes) -> None:
        self._promoted_data = bytearray(page_bytes)

    def read(self, offset: int, length: int) -> bytes:
        validate_slice(self._original_size, offset, length)
        if length == 0:
            return b""
        if self.is_promoted:
            return bytes(self._promoted_data[offset: offset + length])
        return self._read_compressed(offset, length)

    def write(self, offset: int, data: bytes) -> None:
        validate_slice(self._original_size, offset, len(data))
        if not data:
            return
        if self.is_promoted:
            self._promoted_data[offset: offset + len(data)] = data
            self._record_write_amplification(len(data))
            return
        self._write_compressed(offset, data)

    def stats(self) -> CompressionStats:
        if self.is_promoted:
            return CompressionStats(
                format_name=self._format_name,
                original_size=self._original_size,
                stored_size=self._original_size,
                metadata_bytes=0,
                random_access_cost=1,
                write_amplification=self._write_amplification,
                promoted_to_raw=True,
                notes={"fallback": "RAW"},
            )
        return self._stats_compressed()

    def decompress(self) -> bytes:
        if self.is_promoted:
            return bytes(self._promoted_data)
        return self._decompress_compressed()

    @abstractmethod
    def _read_compressed(self, offset: int, length: int) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def _write_compressed(self, offset: int, data: bytes) -> None:
        raise NotImplementedError

    @abstractmethod
    def _stats_compressed(self) -> CompressionStats:
        raise NotImplementedError

    @abstractmethod
    def _decompress_compressed(self) -> bytes:
        raise NotImplementedError
