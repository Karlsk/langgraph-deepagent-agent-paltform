# Task 0 fix round 1 evidence

Baseline: `7a09a63ac3f684fd5cfec9cf699c190fe613b688`. EXP remains OPEN.

Each unique `fix1-*.command.json` contains the actual command argv/cwd/exit,
installed executable and entry-source hashes, and ten sources captured **before**
the command. Identical bytes share `sources/<sha256>.txt`; every reference points
to the exact immutable bytes for that run. The runner checks each source again
at exit and records any change. Raw `.log` bytes are not normalized.

The fixed sources are the safe wrapper, Python and Node guards, trust inventory,
isolated-worker bootstrap, two refusal smoke scripts, provenance runner and two
unchanged dependency recipe tests. The guard and smoke sources are test-only
verification harnesses, not product runtime changes. No credential/private-env
source is present.

To replay a run on this existing installation: read its manifest, verify each
snapshot SHA, and restore each `probe_sources` file to its recorded path (mkdir
the temporary guard directory first). Check every `trusted_binary_sha256`
against the installed paths in the trust inventory. Then run the recorded argv
from its recorded cwd. Use a new output label; do not overwrite historical logs.
The fixed absolute paths deliberately reject a different installation until its
actual source identities and known launch forms have been reviewed. Restoring
files does not itself start a service, DB, install a package or make a request.

`fix1-focused-frontend-01/02` are retained harness refusals. The first strict fork
rule mistakenly expected an extra `module` condition. A second still-refused run
printed only the installed worker path/argv/execPath and a boolean environment
comparison. Installed Vitest source and that actual argv establish the final
exact condition list `--conditions node --conditions development`. No product
or old tests changed. Final `fix1-guard-*-02`, focused frontend `-03`, focused
backend `-02`, and all full/quality checks use the corrected guard.

Historical Task 0 logs and snapshots outside this directory are untouched.
Reviews proved that historical guard incomplete; those observations cannot
prove categorical historical zero network I/O. Initial smoke provenance remains
permanently incomplete. Current refusal probes stop before listed native I/O:
Python verifies primary errors before a secondary audit sentinel; Node verifies
replacement markers before calling each listed DNS/transport export.
