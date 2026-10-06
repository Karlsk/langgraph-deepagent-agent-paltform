# Task 2 SPEC review diagnostic evidence

Only one product doubt was investigated: mixed static/dynamic React tool lists bypass static facts, especially in actual pinned child closures.

- `mixed_tools.py` / `run.py` / `command.json` / `raw.log`: first attempt, exit 1. Standalone SQLite metadata setup lacked User model registration; no preparation behavior was reached. Full pre-invocation sources retained.
- `mixed_tools_v2.py` / `run_v2.py` / `command-02.json` / `raw-02.log`: corrected model-registration setup, exit 0. Both actual-child prepare and execute assembly accepted absent_builtin; helper also accepted missing_server__remote when mixed with a ref. Fully literal unknown list rejected. No suites rerun.
- `run_v2-preflight-failed.py.txt`: retained runner-generation mistake. Its baseline manifest path was accidentally renamed to `final-focused-04.command-02.json`, which does not exist; stdlib runner failed before app/probe invocation. It was corrected back to `final-focused-04.command.json` before recording/running command-02. This setup error is not a product finding or TDD result.
- Both command records preserve exact argv, cwd, explicit P6_ALLOW_PG=0 and guard/wrapper identities, timestamps, raw exit and log SHA256. `sources/` holds full immutable content-addressed bytes for all 344 manifest entries (340 original final source/evidence entries plus probe/runner/wrapper/guard). Paths within manifests are relative to this directory, so preserve the entire directory when relocating.
- `line-locations.json`: AST-derived function line metadata from final immutable snapshots, used for report references; no product behavior was re-read from changed files.
- `artifact-integrity.json`: reviewed package/evidence count and final manifest consistency record. All 485 evidence artifact sizes/hashes matched the controller manifest.

All application imports went through the existing offline wrapper and inherited guard. No real network/LLM/PostgreSQL execution, product edits, git changes, or cleanup. Probe SQLite fixtures were created only in process memory and the successful probe disposed its owned engine.
