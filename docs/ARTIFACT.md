# Artifact appendix

Generated from `claims.toml` and `results/stats.json` on the frozen analysis for **hello**.

| Claim | Statement | Reproduce with | Section |
| --- | --- | --- | --- |
| `piestimate` | the Monte Carlo estimate of pi at the largest sample size is 3.1423 | `make analyze` | 4 |
| `pilo` | lower 95% bound 3.1399 | `make analyze` |  |
| `pihi` | upper 95% bound 3.1448 | `make analyze` |  |
| `nunits` | 36 units were analysed | `make collect` |  |
| `table:pergroup` | Estimate and absolute error by sample size (mean and 95\% bootstrap CI over seeds). | `make analyze` | 4 |

## Environment

`make env` (pinned requirements) or `make container` (Apptainer). Slurm is optional: `make run-local GROUP=<name>`.

## Provenance

`MANIFEST.json` in the artifact zip records the git commit and SHA-256 of every config and of `claims.toml`; `SHA256SUMS` covers every file.
