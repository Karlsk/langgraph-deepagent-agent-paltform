# P3 final acceptance handoff (prepared; NOT RUN)

Only run after Tasks1–8 and independent whole-P3 review. Final source base12744a8; record exact HEAD and dirty state. Target spec and CONTRACT-v2 v2.4.0 take precedence over skill defaults. rdp-imp acceptance.md requires all mandatory PASS/N/A, no conditional milestone completion.

## Required checks

- compileall changed production packages + tests; lint; typecheck.
- One full unit run with strict markers, durations, coverage. Reuse for regression/performance evidence; no redundant whole-suite runs absent code change.
- Full tests/integration/workflow on verified owned PostgreSQL15449; no overlapping migration/test sessions. Genuine SDK tests explicitly opt into guarded in-memory exporter without live network/LLM.
- Coverage >=80% NEW CODE; collect unit + integration cumulative coverage, save JSON/XML and explain changed-line denominator (base12744a8) plus per-module coverage. Exclude only nonexecutable lines, never exclude hard-to-test production branches merely for percentage.
- Frozen RunRecorder, RunContext, NodeMeta, NodeDeps, registry/RunResult signatures compared with contract. No engine imports of host/core/models/Langfuse except explicit composition exceptions.
- Existing application import smoke only after checking side effects and offline guards; never import with ambient real-service configuration.
- Concurrent workflow overlap / atomic hot update, Send row isolation, loop activation lifecycle, safe callback fallback, and filtering-before-pagination mandatory functional evidence. No arbitrary latency SLO; slow tests are investigation cues.

## TC / task mapping

| TC | Tasks | Required evidence | Status |
|---|---|---|---|
| TC-P3-01 | 1,2 | additive preservation migration, running persistence, full columns, complete selected snapshot with safe literal masking, runtime redaction/truncation, exact per-invocation pairing | NOT_RUN |
| TC-P3-02 | 3 | API + nested PG rows, identities, partial failure, all best-effort recorder failures, no duplicate writer | NOT_RUN |
| TC-P3-03 | 4 | invoke/stream each fresh chat run, owner/session/release, children inherit session | NOT_RUN |
| TC-P3-04 | 3,5 | sys/context/result/DB trace identity, root+child same trace | NOT_RUN |
| TC-P3-05 | 5 | real SDK offline spans/usage/trace, parent callbacks/dedupe, retry/error/fallback isolation | NOT_RUN |
| TC-P3-06 | 6 | list/tree/detail/global unified ownership, nonrevealing404, cross-workflow tree, old list compatibility, fixed optional Sunset | NOT_RUN |
| TC-P3-07 | 3 | concurrent same-workflow runs overlap; hot update remains atomic/pinned | NOT_RUN |
| TC-P3-08 | 7 | serial/parallel per-instance index and failures, fan-out/join, ordinary cycle activations, exact loop warning, task-child isolated loop | NOT_RUN |
| TC-P3-09 | 8 | positive TTL/default7, completed debug trees only, release/running descendant protection, cascade + guarded manual SQL | NOT_RUN |

P8 dispatch precise iteration/max_cycles warnings and real Langfuse platform visibility are approved exclusions, record as separate follow-up not mandatory NOT_RUN.

Durable outputs before scratch cleanup: docs/changelog/workflow-reimp/p3-acceptance.md, p3-final-review.md, evidence/p3-acceptance/ (logs/reports/mapping/rulings). Sanitize evidence; no real secrets. Update original spec DoD/README/contract status only according to actual result, preserving historical status boundary. Remove ONLY owned container after durable evidence. No push/merge.

Closure wording locations: README.md lines3–6/current navigation row28 and CONTRACT-v2.md header currently say preflight/planning/in progress. Update current-state wording only after verified acceptance; historical Fix01 P3–P8 boundary statements remain historical or acquire clear date context, not rewritten into claims that P4–P8 are done. p3-preflight.md baseline NOT_RUN must remain identified as baseline; add pointer to final evidence rather than replacing baseline results.
Coverage tool already present (pytest-cov). Use directory selectors `--cov=app --cov=scripts --cov=alembic --cov-branch` and independent coverage data for unit/integration, then combine --keep. Prior Fix01 reports explain changed executable-line intersection and conservative subprocess unmeasured lines. Prior final unit with coverage produced356 SQLite ResourceWarning; do not conceal recurrence or call it new without comparing, and do not repeat broad test runs merely to suppress warning noise. Record current warning source/count/limits honestly.

Task5 review follow-up: confirm actual async chatflow graph/threadpool with genuine SDK exporter acceptance (carried into Task7), not just synchronous upstream RunnableLambda. Task4 actual chat audit and EXP propagation are separate valid evidence but must not be described as that combined test.

Signature audit detail: registry module header already documents private _run_nested compatibility adapter: required positional caller_label implements frozen three-argument WorkflowRunner; optional keyword version/parent preserve private invocation compatibility. CONTRACT-v2 §4.11 sketch omits caller_label and makes keyword arguments required. Compare P3 public frozen ports/signatures exactly and report private adapter explicitly rather than falsely claiming every private sketch is text-identical. Whole-P3 reviewer should assess this unchanged baseline seam if relevant; do not silently edit frozen contract.

Private adapter authority clarification: CONTRACT-v2 §1 item1 explicitly freezes public signatures (公开签名), and spec-fix-01 §3 likewise preserves public signatures. _run_nested is private and its compatibility header is already present at base12744a8; WorkflowRunner public Callable stays verbatim. This is the cited basis for exact-public-signature checking, not an unapproved contract rewrite.

Import smoke prep inspected app.main top-level/lifespan, observability, database/memory/cache constructors at83c2c56: main does call langfuse_init at import, so LANGFUSE_TRACING_ENABLED=false is mandatory; it returns before auth. DatabaseService only creates lazy SQLAlchemy engine, MemoryService keeps None until awaited initialization, cache explicitly lazy. Do not enter ASGI lifespan (would connect/bootstrap host services). Prepared import-smoke.py also blocks Python socket connections; use explicit test-env.sh with cached tiktoken data.
