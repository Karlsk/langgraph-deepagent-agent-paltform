# Task3 fix round 1 implementation report

Status: both Important findings repaired and final same-source gates passed; **FROZEN UNCOMMITTED candidate for two independent scoped re-reviews**. Review-before-commit Step7 remains in effect.

Repair base is the immutable working-tree candidate `bc2b625532047c423b9d3d000eec97c4b43be2c7078f861ac5a51b321744e0ce`, not a commit. HEAD/Task3 cumulative baseline remains `fd9f1e56f95a3abb97f8ddf31b737038fb18ec69`. Both complete original SPEC/QUALITY reports and fix findings were read. No contract/public signature/Phase/exception change, subagent, Node/registry execution, runtime import, host/API/UI/DB work, install/network/LLM operation, staging or commit occurred.

## Findings and bounded repair

**I1 (SPEC I1 / QUALITY Q-I2): original read identity.** A filled `input.one → input.two` at the same template site as unresolved original `input.two` was mistaken for that missing read. Requirement first-use order also determined which original won the `(site, redirected path)` dictionary. The target received no REF_NOT_FOUND for the submitted invalid destination. `_snippet_import_ref_sites` now retains a converged candidate site when an explicitly filled actual original use matches it, while suppressing a site that has only unresolved origins. `_validate_snippet_import` retains the list of all original paths for each `(site, redirected path)`; missing origins can no longer erase a bound origin. A target is formally checked at that actual usage context if any of its recorded originals is filled. No unresolved read guesses a same-named provider; the one-pass rewrite and actual-pathset authority remain unchanged.

Four real new equality cases cover both template orderings with absent versus declared target input.two. The actual initial RED has 1 failed/3 passed: the opposite ordering already surfaced REF_NOT_FOUND, which demonstrates the order-dependence; the declared-target contrasts remained incomplete with only the legitimate missing read. After repair both orders reject the nonexistent filled destination and retain the original input.two as unresolved, with no patch or input mutation. The earlier distinct-target same-site case and missing same-name child-provider isolation also pass.

**I2 (SPEC I2 / QUALITY Q-I1): copied Answer marker scope.** The shared `_check_answer_outlets` remains authoritative for actual target kind and node type. Its copied-node `nodes/<actual index>/is_answer` violation now goes to blockers by copied key scope; missing/root output declaration and unrelated original-node marker issues remain draft. No blanket code downgrade or stricter task-kind policy is added. Four new marked cases compare unknown plugin and valid-code Python on chat versus task targets, using an existing same-key target node so the copied key is renamed and actual candidate index is 1. `source.kind` deliberately disagrees with the target to prove its informational role. Two unmarked contrasts preserve missing root Answer, invalid root answer declaration and unrelated existing invalid marker as draft. Real RED: two chat marked cases failed; task/unmarked contrasts passed.

**M2:** `test_target_unrelated_bad_python_node_is_draft` now names the behavior its unchanged body asserts. No unrun provider Python execution/config scope was expanded. **M1:** four inherited React deprecation warnings remain deferred and visible.

Only `app/workflow/validation.py` and `tests/unit/workflow/test_snippet_prepare.py` change versus the original frozen product/test candidate. Existing topology component mode, default entry activation, source-shape seam, rewriting, hashes, immutable pins and all frozen interfaces remain unchanged. Both controller config/component rulings still apply; Task4 formal selected/necessary Node configuration admission is still required.

## Actual command chronology

Round-local runner archives all configured source/guard/runtime/runner/product/test inputs before each product command, with exact argv/cwd/baseline/repair identity and original merged output. Original Task3 archive is never overwritten. The bootstrap-only attempt is explicitly separated from product commands.

| Round label | Exit / original result |
| --- | --- |
| `red-origin-collision-01` | 1; 1 failed, 3 passed, 63 deselected in 2.67s |
| `green-origin-collision-01` | 0; 6 passed, 61 deselected in 1.23s |
| `red-copied-answer-01` | 1; 2 failed, 4 passed, 67 deselected in 1.02s |
| `green-fix-focused-01` | 0; 79 passed in 1.04s |
| `final-unit-01` | 0; 3844 passed, 442 deselected, 4 warnings in 143.04s (0:02:23) |
| `final-lint-01` | 2; 4 root-owned archive lint errors |
| `final-typecheck-01` | 2; 3 optional-index errors |
| `coverage-final-01` | 0; 748 passed in 4.63s |
| `final-unit-02` | 0; 3844 passed, 442 deselected, 4 warnings in 150.44s (0:02:30) |
| `final-typecheck-02` | 2; 2 empty-tuple-index errors |
| `coverage-final-02` | 0; 748 passed in 3.88s |
| `final-typecheck-03` | 0; 0 errors, 0 warnings, 0 informations |
| `final-lint-02` | 0; All checks passed! |
| `final-unit-03` | 0; 3844 passed, 442 deselected, 4 warnings in 245.82s (0:04:05) |
| `coverage-final-03` | 0; 748 passed in 16.11s |
| `final-evidence-verify-01` | 0; verified 15 completed commands / 408 source snapshot references; 6 final owned files match all final gates; 578 prior evidence files unchanged; 107 original Task3 evidence / 113 frozen candidate files unchanged; public AST and old rewrite unchanged |

`final-lint-01` failed only on root-owned archival reviewer `.py` probes (D100/S101), not Task3 source. Root preserved the original content hashes and renamed those archives to `.py.txt`; root's preservation record owns that change. It is excluded from Task3 ownership and staging. `final-typecheck-01` exposed optional path indexing; the attempted empty-tuple fallback then caused `final-typecheck-02` tuple[()] indexing diagnostics. The final implementation uses explicit non-None path narrowing. No behavior regression or fixture mistake is represented as those static diagnostic failures.

The one failed `final-typecheck-02` **runner bootstrap** attempt encountered a concurrently written shared content-addressed source file before its other writer completed. No product command or full before-source manifest began. Exact argv/exit/raw original wrapper output and the honest absence of a complete inventory are in `bootstrap-typecheck-02.json/.log`; all round source filenames were then independently SHA-verified. Retrying archival sequentially produced the actual completed product manifest. No snapshot bytes were manually repaired or retrospective before-source claim made. A coverage intersection calculation was attempted before coverage03 finished and exited 1 with FileNotFoundError before any calculation/mutation; its raw diagnostic is retained in coverage-calculation-early.log/.json. It is analysis availability, not product RED. Intermediate02 calculated line lists were retained under changed-line-coverage-interim-02-* before writing final03 intersections. Final command launches were sequential for archival; the unchanged runner and final verifier remain archived.

Each in-flight unit finished before any watched-source edits. Earlier full unit/coverage snapshots remain history, not current acceptance. Static gates were run before the final full-unit/coverage commands after the last typing correction. The repeated runs correspond to actual new source snapshots and failed static checks; no passing suite was duplicated solely to inflate evidence.

All product commands source `/private/tmp/p6-03-env.sh` with `P6_ALLOW_PG=0`, UV offline/no-sync and existing guards. Full unit is `uv run pytest -m unit`; lint/typecheck are `make lint`/`make typecheck`. Targeted coverage includes the same prepare/rewrite/export/models/topology/resolver/validation/refs/catalog/chat-catalog/subworkflow/node-debug files as original Task3, with the ten new repair cases. No Node/client/registry operation was initiated by this card.

Final acceptance commands are **final-typecheck-03** (0 errors/warnings/informations), **final-lint-02** (all checks passed), **final-unit-03** (3844 passed / 442 deselected / 4 inherited warnings, 245.82s), and **coverage-final-03** (748 passed, 16.11s). Each exits 0 with identical six owned source hashes and no drift. Prior labels in the table remain explicit historical results.

## Coverage, immutable history and final fingerprints

Added/modified executable line denominator is the diff-added/modified line intersection with raw coverage executed-or-missing statement lines. Repair diff uses the exact frozen original candidate; cumulative diff uses git BASE fd9f1e56. Comments/blank/deleted lines/tests do not inflate it. Both separate raw calculations retain their full line sets and uncovered lists.

| Basis / file | Covered / changed executable | Percentage |
| --- | ---: | ---: |
| repair: app/workflow/snippet.py | 0/0 | 100.00% |
| repair: app/workflow/topology.py | 0/0 | 100.00% |
| repair: app/workflow/validation.py | 13/13 | 100.00% |
| repair: app/workflow/value_resolver.py | 0/0 | 100.00% |
| repair: total | 13/13 | 100.00% |
| cumulative: app/workflow/snippet.py | 182/182 | 100.00% |
| cumulative: app/workflow/topology.py | 7/7 | 100.00% |
| cumulative: app/workflow/validation.py | 220/238 | 92.44% |
| cumulative: app/workflow/value_resolver.py | 21/21 | 100.00% |
| cumulative: total | 430/448 | 95.98% |

Every nonzero changed product-file denominator is >=80%. Repair delta has no uncovered executable line. Cumulative uncovered validation lines are recorded verbatim in `changed-line-coverage-cumulative.json`; they are preserved original defensive/private fallback and old-target draft projection branches, not concealed or claimed covered. The raw coverage source is `coverage-final-03.json`; its actual final run is recorded in `coverage-final-03.command.json/.log`.

| Owned source | Final SHA256 / source snapshot |
| --- | --- |
| `app/workflow/snippet.py` | `d307a5f52e33f7c225fae016e60a8187d94457312223d0cec472cce22ebc1a66` / `sources/d307a5f52e33f7c225fae016e60a8187d94457312223d0cec472cce22ebc1a66.txt` |
| `app/workflow/validation.py` | `9ffd31b857960dc9fa941cac657aecf45e21137af56314cbce202442c73ed243` / `sources/9ffd31b857960dc9fa941cac657aecf45e21137af56314cbce202442c73ed243.txt` |
| `app/workflow/value_resolver.py` | `862f431318e5fe9c2bbecf4ffd00ac1619b9c7254fa794cf3ff90398bcf12606` / `sources/862f431318e5fe9c2bbecf4ffd00ac1619b9c7254fa794cf3ff90398bcf12606.txt` |
| `app/workflow/topology.py` | `de48a8b95bbb062b6406386377f206df8cef23799d97e42ad38813dc1ad9d10e` / `sources/de48a8b95bbb062b6406386377f206df8cef23799d97e42ad38813dc1ad9d10e.txt` |
| `tests/unit/workflow/test_snippet_prepare.py` | `74ec7de230c66c311a7b4b57a8a6d16e60267fc73cea6428dabf98a194dc3c07` / `sources/74ec7de230c66c311a7b4b57a8a6d16e60267fc73cea6428dabf98a194dc3c07.txt` |
| `tests/unit/workflow/test_snippet_rewrite.py` | `9618ae5baabd522daf82778e7c80d5bd681a6e1691d314a459a5f97528c21797` / `sources/9618ae5baabd522daf82778e7c80d5bd681a6e1691d314a459a5f97528c21797.txt` |

All final required manifests match these six exact owned product/test bytes, and `source_changed_during_command={}` for every completed round command. `final-integrity.json` verifies the complete frozen original 113-file snapshot, all original 107 Task3 evidence files unchanged, earlier tracked evidence byte equality, source snapshot filenames, public ASTs and old resolver behavior body unchanged. The final verifier is itself archived before invocation. The original durable `task-3/implementation-report.md` remains historical and unchanged; this separate round report contains the repair status. The workspace Task3 report receives only an append pointing to this handoff.

## Self-review and next gate

Self-review traced actual original-read provenance through preliminary necessary-fact selection and final target checking, verified no missing-only site inspects same-name target facts, and checked copied marker offset/key scope against the shared Answer checker. New tests use actual pure entry calls, no mocks/runtime evaluation. Existing task marker policy, source.kind informational status, same-site distinct refs, provider declaration-only scope and untouched public/default topology behavior remain regression evidence.

The two original Important findings are implementation-fixed, not yet independently closed. Root will package frozen-original→repair diff with exact SHA256 identities and dispatch two fresh scoped read-only seats. No staging or commit occurs before both reviews close. Final P6-03/Task4/model admission/HTTP/DB/UI/LLM or seven-dimensional product acceptance is not claimed. Inherited React warnings and prior Task0/1/Task2 limitations remain deferred. No hooks were handled or configuration changed.
