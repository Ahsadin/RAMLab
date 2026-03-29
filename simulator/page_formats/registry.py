from __future__ import annotations

from typing import List

from .base_delta import BaseDeltaFormat
from .dictionary_tile import DictionaryTileFormat
from .fixed_size_line import FixedSizeLineFormat
from .raw import RawFormat
from .rle import SimpleRLEFormat
from .zero import ZeroFormat


def default_formats() -> List[object]:
    return [
        RawFormat(),
        ZeroFormat(),
        SimpleRLEFormat(),
        BaseDeltaFormat(),
        DictionaryTileFormat(),
        FixedSizeLineFormat(),
    ]
