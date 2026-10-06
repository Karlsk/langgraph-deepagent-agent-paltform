
## Fix round 1 — I1/I2 only

FIX_BASE is `e56241f9b661ba9b81ecbf97f50fab8e1b01c465`. Both independent seats reported the same two Important findings; the original implementation report above and its passing gates remain preserved as historical evidence, not proof that I1/I2 were correct. In particular its original late exceptional-return classification was wrong and is superseded here. Original review reports and the already-answered I2 probe were read; the probe was not rerun. No M1 SDK migration/warning suppression, future task, public signature, data migration, cleanup, worktree, delegation, push, merge or deployment was included.

I1 correction: `_deadline_scope` now observes expiry through the existing `_check_deadline` while the actual root/short-child deadline is still installed on exceptional exit. Only a present debug observer enables that extra check. Its expiry exception is consumed solely to retain the fact; the original business exception is reraised, and the actual token is finally reset. This keeps non-debug exceptional behavior unchanged and preserves original diagnostics while reporting failed/TIMEOUT after actual late returns. No error text inference, new public port or exception family was introduced.

I1 regressions first corrected the existing Event-controlled late fail=True assertion to TIMEOUT, added a not-yet-expired exceptional return, and added real compiled short-child late/early exceptions with no later node, original diagnosis and next-request/context reset. A compatibility test proves the non-debug scope preserves the exact original exception object after expiry. Earlier successful late returns and false TIMEOUT text controls remain in the executed focused suite.

I2 correction: formal HTTP request shaping was extracted into private `_normalize_request` and its method/mapping helpers in `nodes/http_node.py`. Both the existing `_resolve_request` and host pure preparation call it. The old `_check_method` and `_as_mapping` signatures remain forwarding wrappers. This is one allowlist/normalization implementation, retaining POST default, query fallback for absent/null params, explicit params precedence, empty mappings, body values and original runtime validation error messages. Pure preparation maps rejected resolved fields to a value-free `DEBUG_INPUT_INVALID` at definition/nodes/0/inputs. It constructs no node/client and performs no DNS/HTTP; SSRF, transport, retry and mock paths stay in the actual runtime.

I2 regressions bind schema-correct values through original expressions: BOGUS method, empty URL, headers list, params string, query list, and null params with invalid query. All six must fail pure preparation with safe locator and zero factory/node-constructor/start_run/DNS/httpx calls. Five valid/default/alias cases compare actual pure admission with formal `_resolve_request`, including empty params overriding query and null params falling back to query. The pure admission tests do not use a node as the preflight implementation; legal-case comparison constructs the formal node only after admission has completed.

Private costs match the approved ruling: one local exceptional-exit observer check and extraction of existing HTTP field validation with two consumers; existing private wrapper signatures and all public interfaces are retained. Only three product files and two existing test files changed.

### RED/GREEN and all failures

- `guard` exit 0 preceded app regression tests and verifies current offline denial of DNS/socket/psycopg/native/pool/subprocess routes. Wrapper bootstrap checks the real cached tokenizer; `environment` preserves actual safe runtime environment and installed dependency versions. P6_ALLOW_PG=0 throughout; zero real network/LLM/PG.
- `red-i1` exit 1: 2 failed /3 passed /4 deselected. The actual existing model Event test and actual compiled shorter-child test both exposed late exceptions incorrectly classified EXECUTION_FAILED. The raw logs retain original errors and observed assertions.
- `red-i2` exit 1: 9 failed /2 passed /44 deselected. This includes genuine semantic rejections still admitted and a harness mistake: the first fixture bound HTTP query to reserved `input.query`, triggering an existing binding rule instead of exercising HTTP mapping shape. No Task1 rule was changed. The fixture uses independent `request_query` input after correction.
- `red-i2-corrected-fixture` exit 1: exactly 6 rejected-field regressions fail because an execution is still admitted; all 5 legal/default/alias controls pass. This was observed before any I2 product edit.
- `green-i1-i2` exit 0: 16 passed /48 deselected after the minimal fixes. The subsequent non-debug error-identity compatibility case and formatting are included in all final gates.
- `format` exit 0 intentionally changes only formatting in the two test files. All final gate source changes during commands are empty. No failed run was deleted or relabeled as a successful gate.

Each invocation's `*.command.json` preserves actual argv/cwd/env/wrapper+guard hashes, exit, full BEFORE app/test/installed LangGraph/LangChain-core/Langfuse sources and content-addressed byte snapshots. Its `.log` is complete raw output. `fix-round-1/commands.md` is the exact executed-command index. Original candidate evidence and warnings remain intact. The code-only coverage basis is this fix baseline, not the original Task4 baseline; moved HTTP statements are explicitly counted by the same added/replaced-line intersection rule, not claimed to be novel business logic.

No production/platform/real-network or PG persistence claim is made. M1 remains tracked: actual React deprecation warnings, SQLite ResourceWarnings whose GC location is not allocation ownership, and prior captured SDK warnings. No suppression or broader SDK migration was performed. Independent limited re-review remains with the controller.

### Final fix gates and coverage

| Label | Actual result |
| --- | --- |
| focused-final | 239 passed, 4 React deprecation warnings, 9.72s; exit 0 |
| unit-final | 3520 passed, 418 deselected, 327 warnings, 165.27s; exit 0 |
| lint-final | make lint: all checks passed; exit 0 |
| typecheck-final | make typecheck: 0 errors, warnings, informations; exit 0 |
| compile-final | python -m compileall -q app; exit 0 |
| source-audit-final | unchanged existing signatures/frozen files, engine-host imports=[]; exit 0 |

The six final gates each contain the same 1,025 BEFORE sources, with no in-command change, and every entry matches current bytes. `fix-round-1/final-proof.json` verifies that identity. Packaging adds only this evidence helper/report/metadata after gates (its own runner manifest has 1,026 entries); product/test/dependency source remains unchanged. No passing suite was duplicated after evidence-only edits. The 65 cases in the two single-node files include 15 additional parameterized cases since the candidate, plus correction of the existing late-exception assertion.

Fix-only added executable statement coverage: **36/39 = 92.3076923076923%** against FIX_BASE. The denominator is inserted/replaced diff lines intersected with coverage.py executable statements, including moved HTTP validation; it is not branch or production coverage. Exact line sets and source hashes are in `fix-round-1/source-coverage-audit.json`: rules 7/7, HTTP 23/26, host 6/6. Missing added HTTP lines 113/114 are the non-string method branch and 204 is the retained private mapping forwarding wrapper. Whole-app unit statement coverage is separately 13,560/15,200 = 89.21052631578948%.

Raw coverage hashes:

| File under fix-round-1 | SHA-256 | Bytes |
| --- | --- | --- |
| unit-final.coverage | `ba9e8829f7907fae9a47929e0d5f326e2339881775ba60708ce679087b295d12` | 94208 |
| unit-final-coverage.json | `7d998e3a11b2e2bc51bf7e173dacea47f6e119a7999a2d8c22e4278e586fdb60` | 861934 |
| source-coverage-audit.json | `4fa2509d9fde433abc086765cca051691932b2cc84e636fe24fa8084f8f19598` | 4100 |

Owned product/test source hashes:

- `app/services/workflow/node_debug.py` — `53e528724a5f6bc5eb3d305c35a07cd9d81af99e40eb8e2ccf632537a66b1884`
- `app/workflow/nodes/http_node.py` — `6442833e5380d56d30aedcb8962469df523528367a82878b10be2d30ed94ef68`
- `app/workflow/rules.py` — `2d8e513acf85cef0dbe2ca8204aaf3c7604c1d87d44deac9731051e8317c984a`
- `tests/unit/workflow/test_single_node_execution.py` — `be2112d6e48ef03345ac7a41d33c2b01cd6f43ca96f67d3ca0172bee4a8f7654`
- `tests/unit/workflow/test_single_node_isolation.py` — `d8b1f2379624a6c52d447fa104febe20285b1edae3bba96477da1def7e3f6928`

All other owned files are only the two appended Task 4 reports and exact new `fix-round-1/owned-files.txt` entries (logs, commands, snapshots, wrapper/guard, source-only helpers and coverage bytes). No controller/review artifacts, old resources or earlier evidence files are staged. Commit subject: `fix(workflow): validate debug HTTP fields and late failures`. This is a locally verified candidate for independent limited re-review, not a claim of review approval.
