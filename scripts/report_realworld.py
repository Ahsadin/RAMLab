from __future__ import annotations

from pathlib import Path


def print_report(path: Path) -> None:
    print(path.read_text(encoding="utf-8"))
    print()


def main() -> None:
    print_report(Path("results/exp02_trace_mining/collection_report.md"))
    print_report(Path("results/exp03_page_taxonomy/taxonomy_report.md"))


if __name__ == "__main__":
    main()
