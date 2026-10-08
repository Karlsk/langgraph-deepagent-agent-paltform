# P6-03 Task 1 evidence

Baseline: `2580835d921a6ae5ef2a7ba2862d43a6e3cda111`.
Only TC-P6-03-01 shared models/HTTP DTOs and six ISSUE_CODES were implemented.
See [implementation report](implementation-report.md) for results and boundaries.

Each `.command.json` records cwd, exact argv, actual exit, trusted binary SHA256,
and sources captured **before** its corresponding raw `.log`. Source bytes are
content-addressed in `sources/<sha256>.txt`; the runner checks they remain unchanged
at exit. RED records the two product model files as absent. Historical failed runs
are retained. Sources include the repaired wrapper/guards/trust inventory/bootstrap,
smokes, recipe probes, the new runner and coverage configuration, the actual DSL,
and Task 1 product/test files. A schema probe is additionally recorded after creation.
No private DSN/environment source was read or copied.

Replay on this installation by verifying each source and installed binary SHA,
restoring the manifest sources to their recorded paths, and running the exact argv
from the recorded cwd with a new label. Do not overwrite logs or CLOSED EXP bytes.
Every product run sourced `/private/tmp/p6-03-env.sh`, with `P6_ALLOW_PG=0`.
The test-only guards retain their documented ordinary-I/O and sentinel-independence
boundaries; they are not an arbitrary-native-code security guarantee.

`coverage-models-final.json` is the focused final coverage data.
`changed-line-coverage.json` intersects baseline-to-final added lines with its
executable statements. New files are wholly added. The six frozenset literal lines
in validation.py add no independently executable coverage.py statements; they are
exercised by the code membership assertion. All 168 changed executable statements
in the two new product files were covered; unchanged validation.py statements are
not represented as part of this card's changed-line denominator.
