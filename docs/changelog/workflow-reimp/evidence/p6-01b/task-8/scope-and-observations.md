# Task 8 scope and remaining observations

This is implementation evidence, pending independent task review, whole-change review, and formal `rdp-verification`. It does not close the spec, navigation, CONTRACT status, or P6-02/03.

## Corrected product boundaries

The private workflow turn guard covers the outer runtime's initial checkpoint read, input preparation, actual graph execution, awaited checkpoint completion, and final state projection. PostgreSQL advisory ownership and checkpoint writes share the same leased connection. A lost owner connection cannot borrow another writer and overwrite a later turn. Pool contenders release their lease before tenacity exponential backoff. The single-connection saver form opens a separate owner connection to avoid reentrant advisory ownership. Independent sessions remain concurrent. Shallow request-local runtime/graph copies preserve the shared compiled graph. Memory savers have only process-local exclusion.

Workflow input always represents the newly submitted question: an unfinished prior checkpoint does not resume an old side-effecting workflow question. Deepagents HIL input preparation remains unchanged. A loss after inner business success can still leave that business success in audit while outer checkpoint delivery fails; no false `answer_final` is emitted. The integration test proves the old business question executes once and the next question is used.

Metadata authorization reads only the task hash; actual replay still loads and validates the entire prefix to establish completion. The saved performance probe is an in-memory scaling smoke, not a deployed Valkey latency benchmark. The structural transport assertion proves the removed redundant payload read.

## Boundaries intentionally not claimed solved

Destructive history operations retain their pre-existing concurrency semantics: `WorkflowAppRuntime._clear` calls `adelete_thread` directly (runtime.py around line 1083); global `delete_thread_checkpoint` does so around line 1301. They do not acquire this invocation guard. Concurrent clear/delete can race a running turn. Workflow graph rebuild remains unsupported. This change makes no claim about destructive-history serialization, and no frozen API semantics were silently changed. Plain history reads can observe already committed in-progress input; that differs from losing a completed turn.

There is no fairness SLA, lock-acquisition timeout, OS-process stress benchmark, deployed Valkey latency claim, or external LLM call. PG integration exercises independent runtime/graph/connection owners against server-side advisory exclusion. A hung business invocation retains its owner until cancellation/connection loss; existing task lifecycle rules still apply.

## Historical and verification limitations

Original raw Task 1 and initial six-case Task 2 RED outputs were not found; the historical inventory retains reports/reviews without inventing raw output. Older P6-01A coverage was excluded. Task 5 model fixture and Task 6 tokenizer network incidents are retained with their original evidentiary limits.

Early Task 8 full-unit output passed tests but its verification guard lacked native PostgreSQL aliases and DNS coverage. This is not zero-outward-network proof. The static probe exposed the psycopg alias gap through sandbox denial; the final bootstrap patches module/class/native entries and denies DNS before resolution. Two integration diagnostic runs were interrupted (exit 130); their partial output is retained and not treated as final acceptance. The final guard smoke separately proves code-level denial and subprocess inheritance.

The unchanged `test_mcp_stdio_registry.py` fixture reproduces an unclosed SQLite ResourceWarning on both the exact original SSE source and current source under forced GC. That demonstrates this warning category for that fixture only; it does not attribute every warning in the broad coverage run. Changed resource lifecycle tests are also checked separately with ResourceWarning promoted to error.

The full integration suite exposed pre-existing revision-order and audit assertions that did not include already approved P5 / P6 contracts. Parent authorized narrowly extending revision restore to w9e5c1a7f3d4, retaining incoming P5 in history-reset setup, and asserting unique nonempty generated execution_id before comparing previous metadata exactly. Direct seeded metadata expectations remain unchanged. No production migration changed.

## Final integration diagnosis and narrow follow-up

The complete-guard broad integration run exited 1 with 390 passed / one failed in 965.97s. The failed pool overlap case reached its 10-second post-release gather watchdog while awaiting the synchronous business worker. Cancellation then closed its event loop, producing a consequent unawaited saver coroutine warning during teardown. The failure is retained, not labeled baseline or discarded. Earlier same test finished with all four isolation cases in 2.85s; contemporaneous three-case unit guard run took 88.45s. Only test watchdogs were increased (up to 60s); the 0.4s scheduled overlap, release-before-completion order, both history pairs, exactly-once audits and different-session progress-before-release assertions remain. No product timeout changed. Final scoped PG reruns cover the final source.

A separate self-review found a true acquisition-cancellation ambiguity: server lock ownership could be acquired while result delivery was cancelled, before the release-finally region. A valid RED showed the lease returned without close. The guard now closes the uncertain connection on execute/fetch exceptions, with cancellation and driver-error tests. Broad integration coverage for the old guard file is explicitly excluded; final unit and focused PG supply its final-source coverage.

The failed integration raw pytest output included a private disposable test DSN in a SimpleNamespace fixture representation. One unsanitized tool traceback excerpt exposed that credential in conversation tool output; this cannot be retracted. Originals remain private, persisted/read-back evidence is redacted, fixture DSN repr is now suppressed, and final artifacts are scanned against the exact private values without printing them. No production credential is claimed exposed; no repository artifact may contain this disposable credential.
