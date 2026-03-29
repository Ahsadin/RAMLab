# Experiment 3 Page Taxonomy

## Status
Implemented lightweight first pass as of 2026-03-24.

## Hypothesis
A simple rule-based taxonomy over collected page samples can expose recurring families and show which exact baseline formats are worth carrying forward.

## Design
- Classify collected Browser and IDE pages with fixed labels.
- Keep labels conservative and exact-branch-safe.
- Rerun the exact baseline formats on the same labeled page samples.
- Use the resulting evidence to propose candidate page families without overclaiming.

## Metrics
- family distribution
- compression ratio by family and format
- metadata overhead by family and format
- random read latency proxy
- write amplification proxy
- promotion frequency

## Failure modes
- nearly everything lands in one family
- best baseline is always RAW
- winning formats only win with unacceptable write or access costs

## Exit criteria
- taxonomy outputs exist under `results/exp03_page_taxonomy/`
- baseline rerun outputs exist under `results/exp03_page_taxonomy/`
- candidate family evidence is recorded with failure notes
- short report recorded in this directory

## Artifacts
- `results/exp03_page_taxonomy/taxonomy_page_summaries.csv`
- `results/exp03_page_taxonomy/taxonomy_distribution.csv`
- `results/exp03_page_taxonomy/realworld_baseline_results.csv`
- `results/exp03_page_taxonomy/realworld_baseline_summary.csv`
- `results/exp03_page_taxonomy/taxonomy_report.md`
- `experiments/exp03_page_taxonomy/REPORT_2026-03-24.md`

## Commands

```bash
make taxonomy
make realworld
make report-realworld
```

## Report location
- `experiments/exp03_page_taxonomy/REPORT_2026-03-24.md`
