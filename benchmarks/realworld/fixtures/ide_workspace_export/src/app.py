from pathlib import Path

def load_pages(root: Path) -> list[bytes]:
    pages = []
    for path in sorted(root.rglob("*.bin")):
        data = path.read_bytes()
        if data:
            pages.append(data)
    return pages

def summarize(page: bytes) -> dict[str, float]:
    zeros = page.count(0)
    return {"zero_fraction": zeros / len(page), "size": float(len(page))}

if __name__ == "__main__":
    sample = b"RAMLab" * 128
    print(summarize(sample))
