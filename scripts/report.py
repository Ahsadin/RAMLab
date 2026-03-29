from __future__ import annotations

from pathlib import Path

from benchmarks.workload_runner.main import run, write_csv, write_md


def main() -> None:
    rows = run()
    write_csv(rows)
    write_md(rows)
    report_path = Path("results/exp01_baselines/benchmark_report.md")
    print(report_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
