# Task 2 QUALITY readonly fact diagnostic

One invocation investigates one named new doubt: caller identity-map state may override committed readonly fact rows. No test suite rerun.

- `session_facts.py`: two cases, a pinned actual child snapshot and an unavailable provider. Both cases retain caller loaded/dirty objects and independently SELECT scalar committed database values.
- `run.py`: verifies all 340 final acceptance source entries, archives their complete bytes plus probe/runner/full wrapper/guard (344 entries) before app invocation, writes exact argv/environment/provenance, then saves raw output/exit/log SHA256.
- `command.json` / `raw.log`: exit 0. Both preparation modes select uncommitted child body despite committed database body unchanged; disabled committed provider is accepted from dirty enabled=True caller object. Original pending states are preserved. Exit is observation, not an acceptance claim.
- `sources/`: immutable content-addressed full source text. Preserve entire directory when copying; manifest snapshot paths are relative.

App process used full `/private/tmp/p6-02-env.sh` with P6_ALLOW_PG=0. No network/model/tool/PG execution; local in-memory SQLite only; engine disposed in finally. No product or git-state mutation. Findings and independent severity reasoning are in `../task-2-quality-review.md`.
