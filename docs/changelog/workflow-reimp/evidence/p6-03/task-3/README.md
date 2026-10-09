# Task3 evidence

Read [implementation-report.md](implementation-report.md) for scope, all actual RED/GREEN/failed/interim/final outcomes, review boundaries and handoff. This directory is Task3-owned; controller rulings remain outside it.

- `*.command.json`: exact command, cwd, baseline, before-source inventory, trusted binary fingerprints, exit and source drift.
- `*.log`: original unmodified merged command output.
- `sources/<sha256>.txt`: complete immutable before-source bytes, including runner/guards/environment and product/test inventory.
- `coverage-final.json` and `changed-line-coverage.json`: preserved pre-shape-seam snapshot, not final acceptance.
- `coverage-final-02.json` and `changed-line-coverage-final.json`: final raw whole-file coverage and changed executable intersection against BASE.
- `final-integrity.json`: raw-log hashes, source snapshot verification, final owned hashes and prior evidence byte preservation.

Candidate is intentionally uncommitted pending independent SPEC/QUALITY closure. Do not rewrite raw evidence to clean whitespace.
