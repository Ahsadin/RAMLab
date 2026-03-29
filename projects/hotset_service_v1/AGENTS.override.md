# Hotset Service v1 Rules

- This project is the first live RAMLab product slice, not a paper-only replay demo.
- Keep the claim narrow: same dataset, same API, same trace, same budget, `truth` vs `raw` vs `ramlab`.
- Do not claim OS RAM expansion, kernel integration, or universal workload wins.
- Keep the service exact. If a request cannot be served exactly inside budget, fail with `BUDGET_EXCEEDED`.
- Keep the comparison honest: same logical block layout for every mode, same response shapes, same response hashes.
- Prefer small, inspectable Python code over frameworks or abstractions.
- Save generated outputs only under `results/hotset_service_v1/`.
