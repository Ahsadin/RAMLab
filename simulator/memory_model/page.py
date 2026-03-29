from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PageAccess:
    page_id: str
    offset: int
    length: int
    op: str
