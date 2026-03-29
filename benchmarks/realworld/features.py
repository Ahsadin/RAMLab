from __future__ import annotations

import math
from collections import Counter


WORD_SIZE = 8
DELTA_FRIENDLY_THRESHOLD = 0.8
POINTER_RICH_THRESHOLD = 0.5
POINTER_MIN = 1 << 20
POINTER_MAX = 1 << 48


def shannon_entropy(page_bytes: bytes) -> float:
    if not page_bytes:
        return 0.0
    counts = Counter(page_bytes)
    total = len(page_bytes)
    entropy = 0.0
    for count in counts.values():
        probability = count / total
        entropy -= probability * math.log2(probability)
    return round(entropy, 4)


def zero_fraction(page_bytes: bytes) -> float:
    if not page_bytes:
        return 0.0
    return round(page_bytes.count(0) / len(page_bytes), 4)


def chunk_repeat_fraction(page_bytes: bytes, chunk_size: int = WORD_SIZE) -> float:
    if not page_bytes:
        return 0.0
    seen: Counter[bytes] = Counter()
    repeated_bytes = 0
    total_bytes = 0
    for start in range(0, len(page_bytes), chunk_size):
        chunk = page_bytes[start: start + chunk_size]
        if len(chunk) < chunk_size:
            break
        seen[chunk] += 1
        total_bytes += len(chunk)
    for chunk, count in seen.items():
        if count > 1:
            repeated_bytes += count * len(chunk)
    if total_bytes == 0:
        return 0.0
    return round(repeated_bytes / total_bytes, 4)


def word_delta_score(page_bytes: bytes) -> float:
    words = [
        int.from_bytes(page_bytes[idx: idx + WORD_SIZE], byteorder="little", signed=False)
        for idx in range(0, len(page_bytes), WORD_SIZE)
        if len(page_bytes[idx: idx + WORD_SIZE]) == WORD_SIZE
    ]
    if len(words) < 2:
        return 0.0
    small_deltas = 0
    total = 0
    for left, right in zip(words, words[1:]):
        delta = right - left
        total += 1
        if -(1 << 15) <= delta <= (1 << 15) - 1:
            small_deltas += 1
    return round(small_deltas / total, 4)


def pointer_density_estimate(page_bytes: bytes) -> float:
    words = [
        int.from_bytes(page_bytes[idx: idx + WORD_SIZE], byteorder="little", signed=False)
        for idx in range(0, len(page_bytes), WORD_SIZE)
        if len(page_bytes[idx: idx + WORD_SIZE]) == WORD_SIZE
    ]
    if not words:
        return 0.0
    pointer_like = 0
    for value in words:
        if value == 0:
            continue
        if value % 8 != 0:
            continue
        if POINTER_MIN <= value < POINTER_MAX:
            pointer_like += 1
    return round(pointer_like / len(words), 4)


def ascii_fraction(page_bytes: bytes) -> float:
    if not page_bytes:
        return 0.0
    printable = sum(1 for byte in page_bytes if byte in b"\t\n\r" or 32 <= byte <= 126)
    return printable / len(page_bytes)


def classify_page(
    *,
    entropy: float,
    zero_fraction_value: float,
    byte_repeat_fraction: float,
    word_delta_score_value: float,
    pointer_density: float,
    ascii_fraction_value: float,
) -> str:
    if zero_fraction_value >= 0.95:
        return "zero-heavy"
    if zero_fraction_value >= 0.75 and entropy <= 2.5:
        return "sparse-bitmap"
    if pointer_density >= POINTER_RICH_THRESHOLD:
        return "pointer-rich"
    if word_delta_score_value >= DELTA_FRIENDLY_THRESHOLD:
        return "delta-friendly"
    if byte_repeat_fraction >= 0.55:
        return "repeated-structure"
    if ascii_fraction_value >= 0.8 and 3.0 <= entropy <= 6.8:
        return "tokenizable-text-code"
    return "incompressible"


def candidate_formats_for_label(label: str) -> list[str]:
    mapping = {
        "zero-heavy": ["ZERO", "RLE"],
        "sparse-bitmap": ["RLE", "ZERO", "DICT_TILE"],
        "pointer-rich": ["BASE_DELTA", "FIXED_SIZE_LINE", "RAW"],
        "delta-friendly": ["BASE_DELTA", "FIXED_SIZE_LINE"],
        "repeated-structure": ["DICT_TILE", "RLE"],
        "tokenizable-text-code": ["DICT_TILE", "RAW"],
        "incompressible": ["RAW"],
    }
    return mapping.get(label, ["RAW"])
