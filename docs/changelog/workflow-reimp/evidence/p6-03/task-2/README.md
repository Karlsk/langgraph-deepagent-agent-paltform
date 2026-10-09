# P6-03 Task2 evidence

Baseline `be15c24cee82a23755a5b3221af7f9bc519586cb`; TC-P6-03-02 pure original-scope export only. See [implementation report](implementation-report.md) for TDD, shared default behavior, coverage, warnings and Task4 admission obligations.

Unique `.command.json` records retain exact argv/cwd, actual exit, installed binary identities and pre-command content-addressed sources. Raw `.log` files and all failed attempts remain unchanged. `coverage-export-final.json` is the final actual coverage; `changed-line-coverage.json` counts changed executable product lines against the baseline; `evidence-integrity.json` verifies retained snapshots and final source consistency.

All accepted final checks use the repaired Task0 wrapper/guards with `P6_ALLOW_PG=0`. No private DSN/env bytes are read or copied. Source snapshots include every modified product/test file and the actual wrapper, guards, bootstrap, runner and trusted inventory. Initial RED explicitly records snippet.py as absent. CLOSED EXP historical artifacts were not edited.

Final four product checks retain the earlier Task2 runner bytes. Its inventory later gained the evidence-verifier source for self-audit commands; those retain their later runner bytes. No command reports source changes during execution. See the report for the self-verifier first-run failure and this explicitly documented post-run runner drift.

Replay on this installation: verify each snapshot and installed binary hash, restore its recorded sources to the recorded paths, then run the recorded argv/cwd with a fresh output label. Never overwrite original logs. Guard coverage and sentinel independence keep their previously documented boundaries.
