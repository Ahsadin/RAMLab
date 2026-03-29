from __future__ import annotations

import random
from typing import List

PAGE_SIZE = 4096


def zero_page() -> bytes:
    return bytes(PAGE_SIZE)


def repeated_page(token: bytes = b"ABCD") -> bytes:
    if not token:
        raise ValueError("token must be non-empty")
    repeats = PAGE_SIZE // len(token)
    rem = PAGE_SIZE % len(token)
    return token * repeats + token[:rem]


def delta_page(word_size: int = 8, base: int = 1_000_000, jitter: int = 4) -> bytes:
    data = bytearray()
    for i in range(PAGE_SIZE // word_size):
        value = base + i + random.randint(-jitter, jitter)
        data.extend(int(value).to_bytes(word_size, byteorder="little", signed=False))
    return bytes(data[:PAGE_SIZE])


def line_delta_page(line_size: int = 64, word_size: int = 8, base: int = 2_000_000, jitter: int = 3) -> bytes:
    data = bytearray()
    words_per_line = line_size // word_size
    line_count = PAGE_SIZE // line_size
    for line_idx in range(line_count):
        line_base = base + line_idx * 256
        for word_idx in range(words_per_line):
            value = line_base + word_idx + random.randint(-jitter, jitter)
            data.extend(int(value).to_bytes(word_size, byteorder="little", signed=False))
    return bytes(data[:PAGE_SIZE])


def dictionary_page(tile_size: int = 16, unique_tiles: int = 4) -> bytes:
    if tile_size <= 0:
        raise ValueError("tile_size must be positive")
    if unique_tiles <= 0:
        raise ValueError("unique_tiles must be positive")
    tiles = []
    for tile_idx in range(unique_tiles):
        tile = bytes(((tile_idx * 29) + offset * 7) % 256 for offset in range(tile_size))
        tiles.append(tile)
    page_tiles = PAGE_SIZE // tile_size
    return b"".join(tiles[(tile_idx * 3) % unique_tiles] for tile_idx in range(page_tiles))


def sparse_page(nonzero_ratio: float = 0.02) -> bytes:
    if not 0.0 <= nonzero_ratio <= 1.0:
        raise ValueError("nonzero_ratio must be between 0 and 1")
    data = bytearray(PAGE_SIZE)
    count = int(PAGE_SIZE * nonzero_ratio)
    for idx in random.sample(range(PAGE_SIZE), count):
        data[idx] = random.randint(1, 255)
    return bytes(data)


def random_page() -> bytes:
    return bytes(random.getrandbits(8) for _ in range(PAGE_SIZE))


def mixed_pages(seed: int = 7, count_per_family: int = 8) -> List[tuple[str, bytes]]:
    random.seed(seed)
    pages: List[tuple[str, bytes]] = []
    families = [
        ("zero", zero_page),
        ("repeated", repeated_page),
        ("delta", delta_page),
        ("line_delta", line_delta_page),
        ("dictionary", dictionary_page),
        ("sparse", sparse_page),
        ("random", random_page),
    ]
    for name, fn in families:
        for _ in range(count_per_family):
            pages.append((name, fn()))
    return pages
