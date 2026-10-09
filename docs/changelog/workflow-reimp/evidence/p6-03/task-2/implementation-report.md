# TC-P6-03-02 implementation report

Status: implemented and verified; controller-owned independent SPEC/QUALITY review is pending. This is Task 2 only, not complete P6-03 product acceptance.

Baseline: `be15c24cee82a23755a5b3221af7f9bc519586cb`, existing `workflow-reimp` checkout. Task0 CLOSED EXP and Task1 model/DTO closure were consumed. No worktree, subagent, runtime service, package installation, real network/LLM/DB call, retained-resource cleanup, push, merge or deploy was initiated.

## Implementation and authority mapping

| Task2 requirement | Implementation and behavioral evidence |
| --- | --- |
| Exact private interfaces and frozen result classes | `validation._SnippetRefUse`, `_SnippetSourceScope`, `_validate_snippet_source`; `snippet._snippet_selection`, `_SnippetExportResult`, `_export_snippet`. Dataclass freezing and deep source/context isolation tested. |
| Bounded ownership closure before host fact reads | `_snippet_capacity` checks graph counts/container depth/cycles before model/topology work. `_snippet_expand_keys` closes explicit owner/body groups in source order, checks expansion capacity as members are added, uses original incident topology facts and formal loop rules. No child/DB facts are read by selection. |
| Original source-scope proof | The original parsed definition remains intact. `_debug_components` closes the original reverse proof cone and loop ownership; `_analyze_topology` retains original incident edges including opaque outgoing boundaries. `_RefScope`/`_check_ref_site` prove selected node values and retained edge operands; no deleted-edge graph, repaired entry, manufactured chain or full-root-validate/filter pipeline. |
| Relevant pure contracts, unrelated semantic isolation | Existing Python AST/port rules, relevant declarations, formal ref/type/blackbox/visibility/memory/loop rules run only for their required scopes. Unrelated bad Python config, unavailable subflow and root output/Answer incompleteness are ignored. Basic DSL component shape, raw finite JSON and related topology ambiguity still reject. |
| Actual selected child pin closure | `_prepare_subworkflows` selects pins and canonical outputs in a deep proof copy. `check_nesting` proves selected calls' full historical pin/kind/mapping/depth/ID-cycle paths, using full checks within actual child snapshots. Child capacity/finite JSON preflight precedes recursive proof. Unrun source providers contribute their selected output declarations only; their unrelated mappings do not become selected execution scope. Their required snapshots are still counted against capacity. |
| Raw output preservation | Export derives nodes/edges/layout from an isolated raw copy; the normalized proof model is not dumped back as the source. Only explicit child version and selected child outputs are synchronized. `_snippet_wire` preserves absent versus explicit-null defaults, including nested fields. Unknown static config and escaped/literal paths remain unchanged. |
| Boundaries and metadata | Only edges with both endpoints in the expanded selection survive, in source order. External/END edges become `SnippetOmittedEdge` previews; their conditions are neither copied nor scanned for dependencies. Proved internal node references and generated bootstrap/loop cursor references are omitted from external requirements. Actual external paths retain first-use order with distinct relative use locations; parent and child paths remain independent. Metadata has no defaults, values or host secret source names. Undeclared config/secrets/meta types are `None`, never inferred from values. |

Files owned by this card: `app/workflow/snippet.py`, `app/workflow/validation.py`, `tests/unit/workflow/test_snippet_export.py`, `tests/unit/workflow/snippet_fixtures.py`, and this `task-2` evidence directory. No topology/catalog/model/helper byte changes were needed. Controller files and navigation/approval documents are excluded from staging.

## Shared-rule extraction and compatibility

Three existing private helpers gain optional scopes with their original defaults preserved:

- `_subworkflow_config(..., source_only=False)` owns the exact ID/version-only extraction formerly embedded in `_prepare_subworkflows`; the latter now calls that shared extraction. Full/default calls still parse the full original config and reject extra fields. This fixes a source-only provider capacity bypass without duplicating child identity semantics.
- `_node_ref_sites(..., mapping_without_child=False)` keeps the old default child-contract prerequisite; preliminary discovery can scan actual mapping values before child facts are available. Actual typed proof revisits them with the selected child's real fields.
- `_check_loop_configs(..., node_keys=None)` keeps full formal behavior by default while permitting explicit relevant keys.

52 new export tests include literal default-call regression assertions. The 491-test targeted validation/ref/catalog/chat-catalog/subworkflow/debug regression and the 635-test final coverage regression passed. All public functions/classes in `validation.py` have identical baseline/current AST; topology, catalog, DSL, snippet models, HTTP DTO, value resolver (including legacy `rewrite_ref_paths`) and exception models have identical bytes. See `evidence-integrity.json`.

## Host configuration boundary remains mandatory

The controller's fourth Ruling, recorded in `../controller/config-admission-boundary.md`, applies unchanged. This pure layer does not import `nodes.llm_node/http_node/react_node`, because importing those modules registers runtime node types and pulls runtime LLM dependencies. It does not clone those config fields/models. Task4 composition must reuse formal LLM/HTTP/React config models and existing host static admission for selected/necessary nodes before export/prepare, reject relevant invalid configurations, isolate unrelated errors, and avoid Node/client construction, secret resolution or registration. Tests here prove existing pure loop/subworkflow/Python/port/ref/declaration rules, not complete host admission. This is a later-task obligation, not permission to deliver a malformed product snippet.

Actual byte limits, full response-envelope size, authorization/rate limits, consistent committed DB fact reading and transaction ownership remain Task4; key/path binding/rewrite/prepare remains Task3; UI and complete product-chain/real isolated-PG acceptance remain Tasks5/6. Pure export does not claim those guarantees have been tested here.

## TDD evidence and retained failures

Every command record below contains its exact argv/cwd, actual exit, before-command sources and raw log. All product commands source `/private/tmp/p6-03-env.sh` with `P6_ALLOW_PG=0`.

1. `red-export-01`: `uv run pytest tests/unit/workflow/test_snippet_export.py -m unit -v`, exit **2**, expected missing `app.workflow.snippet` interface; runner explicitly records that product file as absent. Initial 39 behavior cases precede implementation. `green-export-01`: **39 passed**, exit 0.
2. `red-child-shape-01`: same focused command, exit **1**, **2 failed/46 passed**. A nonfinite supplied child config incorrectly passed; a circular supplied child config raised during projection. Bounded model-container preflight and finite/copy checks now reject before recursive nesting. `green-child-shape-01`: **48 passed**, exit 0.
3. `red-provider-capacity-01`: exit **1**, **1 failed/48 passed**. A source-only child provider with unrelated invalid mapping skipped capacity discovery, although formal output proof later accepted its child identity. Shared ID/version-only extraction closes this bypass. `green-provider-capacity-01`: **49 passed**, exit 0.
4. `red-pin-notice-01`: focused auto-pin notice case, exit **1**, **1 failed/51 deselected**. The formal warning located the pin but did not identify its final version. The snippet-specific copied warning now contains the actual version; ordinary formal warnings remain unchanged. `green-pin-notice-01`: **52 passed**, exit 0.
5. `lint-interim-01` and `typecheck-interim-01`: real exit **2** from make. First formatting/docstring/unused-import failures and a fixed-length tuple inference error are retained. `lint-interim-02` and `typecheck-interim-02`: exit 0.
6. `final-evidence-verify-01`: self-verification script exit **1** (`KeyError: source_changed_during_command`) because it inspected its own command manifest before its runner had recorded completion. The script now verifies that only its own named pending manifest can omit exit until return; `final-evidence-verify-02` exited 0. This is evidence bookkeeping, not a product/test failure. Original log/manifest/snapshot remain intact.

Additional formal-default and already-working nested-pin/declaration checks characterize shared behavior; they introduced no separate product behavior changes or manufactured RED by mutating old code. Formatting was confined to newly created files and the appended private validation section.

## Final same-source verification

| Record | Exact task check | Actual result |
| --- | --- | --- |
| `final-unit-01` | `source /private/tmp/p6-03-env.sh; P6_ALLOW_PG=0 uv run pytest -m unit` | **3752 passed, 442 deselected, 4 warnings**, exit 0, 197.87 seconds |
| `final-lint-01` | `source /private/tmp/p6-03-env.sh; make lint` | All checks passed, exit 0 |
| `final-typecheck-01` | `source /private/tmp/p6-03-env.sh; make typecheck` | 0 errors/warnings/informations, exit 0 |
| `coverage-export-final` | Focused export/model/formal validation/catalog/subworkflow/single-node/debug tests with `--cov=app.workflow.snippet --cov=app.workflow.validation`, archived config and JSON output | **635 passed, 4 warnings**, exit 0 |
| `final-evidence-verify-02` | Archived source/coverage/integrity verification script | exit 0; all four owned source files match all four final gate snapshots |

The four warnings are existing `LangGraphDeprecatedSinceV10` uses of `create_react_agent` in `react_node.py:132` exercised by one actual React case and three budget cases. They remain open; no node behavior changed. No failures were hidden or overwritten. PG/integration/real network/LLM calls were not enabled. The full unit and coverage processes completed during the intentional interruption; recovery used their completed raw logs and recorded exits instead of starting duplicate tests. A recovery `ps` inventory was denied by the sandbox; no escalation was needed because the original command manifests and terminal test summaries confirmed completion.

Final product SHA256:

- `snippet.py`: `bfbbbc11d1850ecf5ea208c060c423e591d207e35d078fe5955ff4b8713fe313`
- `validation.py`: `3890c4d7dd882c9366f9b084edfdc63d75b13f44a2cca506ff25d2b6ac187ad0`

## Changed executable coverage

`changed-line-coverage.json` intersects actual baseline-to-final added lines with final coverage.py executable statements. New snippet.py is entirely added; test files are verification utilities and are excluded from the product denominator. Full old-file coverage is not substituted for changed-line coverage.

| Product file | Covered / changed executable lines | Coverage |
| --- | --- | --- |
| `snippet.py` | 140 / 145 | **96.55%** |
| `validation.py` | 133 / 143 | **93.01%** |
| Total | 273 / 288 | **94.79%** |

Every nonzero changed product file exceeds 80%. Uncovered added branches are enumerated in the JSON: unavailable/invalid optional capacity branch, defensive post-preflight reparse return, rejected selected layout projection; source adapter direct-invalid selection/parse branches, output-provider discovery/projection, selected Python path, while-item/declaration-depth rejection. Existing formal regressions cover the corresponding shared full-validation rules; this card does not claim 100% branch coverage.

## Evidence provenance and source drift

Each unique `.command.json` stores source snapshots before execution in `sources/<sha256>.txt` and checks them after return. All completed records have `source_changed_during_command={}`. The final integrity check verifies **20 manifests / 441 source snapshot references** and all final source fingerprints; the verification command's own exit becomes available only after the runner returns. Controller independent audit is separate and must not be staged here.

After the four final product checks had completed, the only change to `/private/tmp/p6-03-task2-run-command.py` was appending `/private/tmp/p6-03-task2-verify-evidence.py` to its `SOURCES` inventory. Its command execution, output directory, baseline, trust checks and guard sources did not change. Thus its current SHA differs from the final product-check runner SHA: those checks retain the exact earlier runner bytes, while `final-evidence-verify-01/02` retain the later runner bytes. This is explicit post-run source drift, not drift during a test; no retrospective source replacement and no unnecessary test rerun occurred.

A formatting shell invocation after sourcing the guarded environment emitted `Error in sitecustomize; ... No module named 'psycopg'` when launching the system Python runner, whose environment lacks the project's driver. The actual guarded `uv` product/test processes completed normally; this incidental shell warning did not appear as an accepted product test failure. Subsequent runner invocations use their original unmodified outer environment and source the wrapper inside the recorded child command. Guards retain the Task0 documented ordinary-I/O/sentinel-independence boundaries, not a guarantee against arbitrary native code.

## Self-review and remaining boundaries

Self-review found and corrected child nonfinite/cycle projection, source-only provider capacity omission, premature post-expansion cap placement and missing final-version pin notice. No full-root-validation filtering, graph rewriting, plugin config guessing, host reverse dependency, node instantiation, binding/rewrite/DB/API/UI scope expansion or old helper behavior change was introduced. All frozen public validation APIs and Phase/exception definitions remain unchanged. Required reviews are the controller's next step; the implementer did not spawn reviewers. Task0 historical provenance/guard-sentinel limitations, prior frontend coverage boundaries and Task1 long-term schema-isolation regression recommendation remain open for final review.

## Staging and raw-byte hygiene exception

Only the four owned implementation/test paths and this evidence directory were staged. `git diff --cached --check` reports seven trailing-whitespace locations in the original `red-child-shape-01.log` and `red-pin-notice-01.log`. Raw failure output is deliberately not normalized; source snapshots and historical logs remain byte-exact. The code/test/report/README-only cached check passes. No installed pre-commit hook was found. The controller authorized a single `git -c core.hooksPath=/dev/null commit -m "feat(workflow): export scoped workflow snippets"` to preserve archived bytes and avoid any automatic trim/installation/network action; required unit/lint/type gates were already run on this exact product snapshot. No persistent Git configuration is changed. Exact commit invocation and its actual result are saved separately in `commit-command.json` and `commit.log`.
