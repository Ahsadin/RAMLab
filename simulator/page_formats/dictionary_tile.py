from __future__ import annotations

from dataclasses import dataclass
from math import ceil
from typing import List

from .base import CompressionStats, PageFormat, PromotablePage, replace_range


TILE_SIZES = (8, 16, 32)
HEADER_BYTES = 8


@dataclass
class DictionaryTileEncoding:
    tile_size: int
    dictionary: List[bytes]
    indices: List[int]
    index_bytes: int
    stored_size: int
    metadata_bytes: int


def encode_dictionary_tiles(page_bytes: bytes) -> DictionaryTileEncoding | None:
    best: DictionaryTileEncoding | None = None
    for tile_size in TILE_SIZES:
        if len(page_bytes) % tile_size != 0:
            continue
        tiles = [
            page_bytes[idx: idx + tile_size]
            for idx in range(0, len(page_bytes), tile_size)
        ]
        dictionary_index: dict[bytes, int] = {}
        dictionary: List[bytes] = []
        indices: List[int] = []
        for tile in tiles:
            if tile not in dictionary_index:
                dictionary_index[tile] = len(dictionary)
                dictionary.append(tile)
            indices.append(dictionary_index[tile])
        unique_tiles = len(dictionary)
        index_bytes = 1 if unique_tiles <= 256 else 2 if unique_tiles <= 65535 else 0
        if index_bytes == 0:
            continue
        metadata_bytes = HEADER_BYTES + len(indices) * index_bytes
        stored_size = metadata_bytes + unique_tiles * tile_size
        candidate = DictionaryTileEncoding(
            tile_size=tile_size,
            dictionary=dictionary,
            indices=indices,
            index_bytes=index_bytes,
            stored_size=stored_size,
            metadata_bytes=metadata_bytes,
        )
        if best is None or candidate.stored_size < best.stored_size:
            best = candidate
    if best is None or best.stored_size >= len(page_bytes):
        return None
    return best


class DictionaryTilePage(PromotablePage):
    def __init__(self, original: bytes, encoding: DictionaryTileEncoding | None):
        super().__init__(original, "DICT_TILE")
        self._encoding = encoding
        if encoding is None:
            self._promote_to_raw(original)

    def _tile_bytes(self, tile_index: int) -> bytes:
        dictionary_slot = self._encoding.indices[tile_index]
        return self._encoding.dictionary[dictionary_slot]

    def _read_compressed(self, offset: int, length: int) -> bytes:
        target_end = offset + length
        out = bytearray()
        cursor = offset
        while cursor < target_end:
            tile_index = cursor // self._encoding.tile_size
            tile_offset = cursor % self._encoding.tile_size
            tile = self._tile_bytes(tile_index)
            take = min(target_end - cursor, self._encoding.tile_size - tile_offset)
            out.extend(tile[tile_offset: tile_offset + take])
            cursor += take
        return bytes(out)

    def _write_compressed(self, offset: int, data: bytes) -> None:
        updated_page = replace_range(self._decompress_compressed(), offset, data)
        encoding = encode_dictionary_tiles(updated_page)
        if encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return
        self._encoding = encoding
        self._record_write_amplification(encoding.stored_size)

    def _stats_compressed(self) -> CompressionStats:
        return CompressionStats(
            format_name="DICT_TILE",
            original_size=self._original_size,
            stored_size=self._encoding.stored_size,
            metadata_bytes=self._encoding.metadata_bytes,
            random_access_cost=1 + ceil(64 / self._encoding.tile_size),
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
            notes={
                "tile_size": self._encoding.tile_size,
                "unique_tiles": len(self._encoding.dictionary),
                "index_bytes": self._encoding.index_bytes,
            },
        )

    def _decompress_compressed(self) -> bytes:
        out = bytearray()
        for tile_index in range(len(self._encoding.indices)):
            out.extend(self._tile_bytes(tile_index))
        return bytes(out)


class DictionaryTileFormat(PageFormat):
    name = "DICT_TILE"

    def compress(self, page_bytes: bytes) -> DictionaryTilePage:
        return DictionaryTilePage(page_bytes, encode_dictionary_tiles(page_bytes))
