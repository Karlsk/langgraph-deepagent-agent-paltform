# Task 8 private coordination EXP — CLOSED, not acceptance

Run before dependent product coding at task base `4d9de16c623ca34c17e2b4941f8df76200348464`; installed AsyncPostgresSaver and psycopg/psycopg_pool sources were inspected. The read/execute/write/project interval belongs to the outer AgentAppRuntime template, so guarding only `_run`/`_stream` is insufficient.

The guarded probe (`coordination.probe.txt`) used exact URL and live PostgreSQL identity checks, unique `p6-task8-exp-*` checkpoint identity and finally cleanup. It proved:

- An independent connection can be created using the supplied single saver's connection info, including its password in memory only; it has a different server PID. Session locks are reentrant on a shared connection, so that original connection must not be reused as two owners.
- `pg_try_advisory_lock` excludes a second leased connection without blocking it. A failed acquisition may release its pool slot before tenacity exponential jitter retries.
- `copy(compiled_graph)` followed by assigning a request-local saver does not modify the shared graph's checkpointer. Installed saver accepts a leased AsyncConnection with the original serializer.
- A graph using that exact connection can invoke and reread its two-message checkpoint. Closing the connection prevents another invoke/write; rereading on the original independent saver returns the unchanged pair. This is the fencing boundary, not a separate lock connection plus freely borrowing checkpoint writer.

Attempt 1 exit 1 was sandbox TCP denial before any DB mutation; sanitized raw output is retained in `exp-attempt1.log.gz`. Attempt 2 ran with reviewed escalation and exit 0 (`exp-attempt2.log.gz`). Its closed-connection disposal warning is expected from deliberately closing the leased writer. No LLM or outside endpoint was used. Feasibility alone did not prove product correctness; subsequent host+PG RED and GREEN logs cover it.

Product guard is private `app/services/agents/turn_guard.py`; no frozen port changes. PostgreSQL exclusion is server-wide across independent coordinators (the integration tests use independent runtime/graph objects and independent connection owners). No separate OS-process stress test or distributed fairness/SLO claim is made. MemorySaver fallback only coordinates within one process; deployed replay still requires shared Valkey.
