# TC-P6-03-04 fix round 1/5 — frozen uncommitted candidate

**DONE_WITH_CONCERNS for the bounded implementation and required local gates.** I1 and QUALITY M1 are implemented and verified; M2's four inherited React deprecation warnings remain deferred. Independent fresh scoped SPEC/QUALITY re-review and Step7 commit remain root-owned and pending. No staging/commit was performed; this is not overall P6-03 or real PostgreSQL acceptance.

Workspace/BASE: existing `workflow-reimp`, `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent`, HEAD `7c35148ffe9ae93026ad636b34bec5e1fa1204e9`. Initial frozen candidate identity: `ee2dc513eeb4645c2e1ee671e75ce5946e6d7234d9ab5a90978bad7738f18b89`. This report is separate from the immutable original Task4 report.

Read first: `task-4-fix1-findings.md`, both complete `task-4-spec-review.md` and `task-4-quality-review.md`; consumed the original Task4 brief/global constraints/handoff/preflight, full governing CONTRACT/spec and all nine root rulings. Skills: receiving-code-review, existing rdp-imp/TDD/systematic-debugging; no nested delegation. Reviewer reproduction `.py.txt` source SHA `21db750889acf61af078f8ff9ca0f4746a371a1fc1f178fa83acb95ea9ddc63f` and its existing mapping/evidence were preserved; no archival.py was created.

## Finding mapping and change

| Finding | Correction / proof | State |
| --- | --- | --- |
| I1 from both seats: accepted false-like mock strings bypass static URL and private numeric-IP policies | Only `app/services/workflow/node_admission.py` selected HTTP proof branch changes: after original HTTPConfig validation, assign normalized `cfg.mock_enabled` to the deep proof copy before the unchanged original URL helper; private-IP decision reads `cfg.mock_enabled` directly. No original helper AST, HTTPConfig, Node.config, runtime/save/run or public signature change. | IMPLEMENTED; pending scoped re-review |
| Required export/prepare regressions | 24 real service cases: False / "false" / "0" / True × illegal file scheme / private numeric address with private networks disabled / legal HTTPS × export / prepare. Illegal normalized-false cases422 NODE_POLICY_INVALID inputs/url; legal raw booleans/strings retained in output and original input unchanged; genuine mock allowed with responses. Constructor/factory/register/DNS/client/secret/write spies and blocked DB connect apply after normal API bootstrap. Two more cases require genuine mock responses in export/prepare. | 26 cases PASS |
| QUALITY M1 ineffective draft-node equality | `test_needed_facts_only_and_no_runtime_clients` captures an independent `deepcopy(draft)` before export and compares the entire draft afterward, replacing the shared mutable-list RHS. | IMPLEMENTED / focused PASS |
| M2 inherited warnings | Four existing LangGraph create_react_agent deprecations in original fake React model/tool tests are retained and deferred; no runtime migration in this fix. | DEFERRED, nonblocking |

Only two executable files changed relative to the initial candidate: `app/services/workflow/node_admission.py` and `tests/unit/workflow/test_snippet_service.py`. Full scoped repair diff: `fix-round-1/repair-owned.diff` (127 lines including context/tests). Initial service/API/settings/API tests and every other initial owned path remain unchanged. No new settings, auth behavior, migrations, Task5/6 work, pure engine/model/business behavior, network/LLM/service startup, dependencies or PostgreSQL access.

## Actual RED/GREEN and final gates

The regression was written before the product fix. `red-http-normalized-01` exit1 showed **8 genuine DID NOT RAISE failures, 18 passes, 35 deselected**: "false" and "0" each bypassed illegal literal scheme and private numeric-IP rejection for export and prepare. Boolean False, legal URLs and genuine mocks supplied contrasting passes. Original HTTPConfig's coercion was retained; only the isolated proof control value was corrected.

`green-http-normalized-01` exit0 showed26 passes after correction, but formatting of the test file overlapped that asynchronous command's archival tail: metadata honestly records one test source SHA drift. This interim run is not used as the final same-source gate. `format-owned-01` exit0 separately records that intentional test formatting. The final focused, static and full-unit gates below all match the final six executable SHA values and have **zero source drift**; no earlier log was replaced.

| Final gate | Actual command ID / exit / output |
| --- | --- |
| Focused service + actual ASGI | `final-focused-01`, exit0: **106 passed**,4.74s |
| Whole-repository lint | `final-lint-01`, exit0: **All checks passed**, `make lint` |
| Whole-repository typecheck | `final-typecheck-01`, exit0: **0 errors,0 warnings,0 informations**, `make typecheck` |
| Full unit under product coverage | `final-unit-coverage-01`, exit0: **3950 passed,442 deselected,4 warnings**,167.23s; `coverage run ... -m pytest -m unit` |
| Raw coverage JSON | `final-coverage-json-01`, exit0: actual coverage.py report `coverage-final.json` |
| Provenance/immutable bytes/AST/coverage | `final-evidence-verify-01`, exit0: nine earlier command archives /575 source references verified; final owned sources match all four final gates;791 prior evidence files immutable;202 original Task4 evidence/report files immutable;205 unaffected initial candidate files immutable |

All invocations source `/private/tmp/p6-03-env.sh`, with explicit `P6_ALLOW_PG=0`, offline/no-sync tooling, existing guard and local tokenizer cache. Raw argv/cwd, actual exit/output, trusted binary/source SHA and before-command content-addressed snapshots are in each paired `.command.json` / `.log`. Snapshots were written sequentially. A direct read-only git diff produced cumulative BASE->current new-side hunks; the guarded integrity verifier uses archived baseline files without subprocess. No actual PostgreSQL or real network/LLM call was made.

## PRODUCT-only cumulative changed executable coverage

Initial product gate was417/443 =94.13%; the original worker886/917 table includes test modules and is auxiliary. This fix's source configuration measures **only the four product files**. Actual current coverage.py executable lines intersect cumulative Task4 BASE->candidate new-side git hunks; new service uses all actual executable lines. Comments, non-executable lines and removed old-side lines are excluded; no test lines enter this gate. It is statement/line coverage, not branch coverage. Line sets and actual missed lines are preserved in `changed-line-coverage-final.json`.

| Product file | Covered / denominator | Percent | Missed changed executable lines |
| --- | --- | --- | --- |
| `app/services/workflow/snippet.py` | 161/173 | 93.06% | 61, 64, 114, 139, 155, 157, 205, 236, 262, 275, 281, 309 |
| `app/services/workflow/node_admission.py` | 101/107 | 94.39% | 225, 280, 281, 323, 324, 341 |
| `app/workflow/api.py` | 142/149 | 95.30% | 1734, 1783, 1828, 1831, 1858, 1889, 1890 |
| `app/core/config.py` | 15/15 | 100.00% | none |
| **PRODUCT total** | **419/444** | **94.37%** | each nonzero product file≥80% |

The extra proof assignment adds one executable denominator line; numeric private-address rejection is now exercised, bringing admission to101/107. PG-only reader statements remain unexecuted and disclosed.

## Frozen source identity and preservation

| Executable file | Current SHA-256 |
| --- | --- |
| `app/services/workflow/snippet.py` | `65892b2f409e1a94d6f6a92c56add97e7aa8c9132b28b83ab6c495aab7768093` |
| `app/services/workflow/node_admission.py` | `ea3d50f24c1ebfa2f1be3e193e0a53eae289aa5f98ffabe6732ce4920198969b` |
| `app/workflow/api.py` | `74ad7bfa8e900bf81efc5cbff58b89873e013b98f6149a98b9fc45ee0ef94819` |
| `app/core/config.py` | `8a01ff2be0cc38d2507ba3074bcf48fe343d6e3fbc32beb3de67328043bd5c73` |
| `tests/unit/workflow/test_snippet_service.py` | `795aa69714124e871d33e1baf4b24de6db7cdd0b5383b57074e4b9f3ff935ef3` |
| `tests/unit/workflow/test_snippet_api.py` | `e0ca6f57f3690cde5a3c28a183e711dec4afc68b396df71086781ea2317921d5` |

`final-integrity.json` retains initial candidate identity, every original Task4 evidence SHA (`initial-task4-immutable-census.json`),205 unaffected initial candidate SHAs,791 prior tracked evidence SHAs and frozen module SHAs. It also confirms AST of all68 preexisting API declarations and all five original admission helpers unchanged against BASE. The initial two full reports,45 original raw command archives and snapshots remain byte-identical; no retrospective provenance rewrite. This fix's new directory and report are worker-owned; root controller/status/review/cache files are not.

## Raw command index

These ten implementation commands each have exact raw argv/cwd and full output in the named paired archive; source hash lists are authoritative there. Root requested a concise fix report rather than duplicated argv blocks.

- `baseline-readonly-01`: exit0; empty output; source drift0.
- `final-coverage-json-01`: exit0; Wrote JSON report to docs/changelog/workflow-reimp/evidence/p6-03/task-4/fix-round-1/coverage-final.json; source drift0.
- `final-evidence-verify-01`: exit0; verified 9 commands / 575 source references; six owned final files match all final gates; 791 previous evidence files byte-immutable; initial Task4 archives unchanged; existing host functions AST unchanged; source drift0.
- `final-focused-01`: exit0; 106 passed in 4.74s; source drift0.
- `final-lint-01`: exit0; All checks passed!; source drift0.
- `final-typecheck-01`: exit0; 0 errors, 0 warnings, 0 informations; source drift0.
- `final-unit-coverage-01`: exit0; 3950 passed, 442 deselected, 4 warnings in 167.23s (0:02:47); source drift0.
- `format-owned-01`: exit0; 1 file reformatted, 1 file left unchanged; source drift1.
- `green-http-normalized-01`: exit0; 26 passed, 35 deselected in 2.45s; source drift1.
- `red-http-normalized-01`: exit1; 8 failed, 18 passed, 35 deselected in 3.24s; source drift0.

## Limits and handoff

All original nine-ruling boundaries continue unchanged: snippet operations are measured after normal existing host bootstrap, whose cold imports can register builtins; no categorical bootstrap side-effect guarantee. Raw config is preserved, including accepted false-like strings; normalized values exist only on isolated proof nodes. DNS/reachability/tool advertisements remain formal save/run checks, not snippet certification. The fixed174-byte 413 control envelope can exceed a configured ordinary response limit1 while remaining independently<256; malformed supplied Bearer remains shared422 and missing credentials remain scoped401. Caller state/transactions and existing formal PUT/publish/tasks/chat/SSE/debug/catalog rules retain the initial proofs and passing full regressions.

SQLite proves the local ownership/committed-pending seam only. Real PG repeatable-read/READ ONLY enforcement, actual DB no-write census, product chains and performance/seven-dimensional acceptance remain Task6. No RSS hard cap, universal linear algorithm or production SLO claim. The full suite is passing with four inherited React warnings, not warning-free.

After this report is written, paired `final-package-check-01.command.json` / `.log` is the extra post-document gate: read-only git diff --check, byte-identical fix-report copies, original evidence census, frozen executable fingerprints and actual final gate statuses. It is outside the ten-command index above; its captured actual result is authoritative.

Deliver **FROZEN UNCOMMITTED** fix1 candidate for two fresh scoped independent seats. Root owns disposition/review closure and Step7 approval; no commit/staging until both seats close. Reports are byte-identical at `.superpowers/sdd/2026-10-08-workflow-p6-03-snippet-copy-paste/task-4-fix1-report.md` and `docs/changelog/workflow-reimp/evidence/p6-03/task-4/fix-round-1/implementation-report.md`.
