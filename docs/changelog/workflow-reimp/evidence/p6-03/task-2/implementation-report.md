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

## Task 2 fix round 1 — I1 canonical v2 layout

Repair base: `4273fff5da8998ea316c048272291f5f33439074`. Both independent seats reported I1; their original reports and the single SPEC probe remain separate controller-owned evidence. This appended section supersedes the earlier final-source results for the repaired candidate; the original logs, reports' historical sections and source snapshots are not rewritten.

Root cause and change: the canvas reads/writes `ui_layout.nodes[key]` at `agent-web/src/workflow/v2Graph.ts:156,250–261`, but export filtered the top-level workflow layout dictionary. Export now reads that canonical node map and filters it by the complete expanded selection. The selected records are already deep-copied with the raw draft, so x/y, relative coordinates and extra nested fields survive without workflow metadata or unselected records. Fixtures now match this actual v2 draft shape. No flat-layout compatibility rule or position synthesis was introduced.

The initial minimal read also exposed two named boundaries: raw `JsonValue` required narrowing before `.get` (the retained typecheck recorded six errors), and the formal DSL only guarantees that `ui_layout` itself is an object. A null/list/string/number/bool `ui_layout.nodes` previously raised `AttributeError` before the payload validation handler. A minimal object guard now returns `DSL_SHAPE_INVALID` at `definition/ui_layout/nodes` with no snippet and unchanged source. This is a pure-layer diagnostic for later host 422 mapping; no HTTP behavior is implemented or claimed here. `validation.py`, public signatures, node implementations and the Task 4 config-admission boundary remain unchanged.

### Actual RED/GREEN and final checks

| Round-local record | Result and scope |
| --- | --- |
| `red-layout-01` | exit 1; 5 failed, 4 passed, 51 deselected. Canonical positions/extra fields and loop layout were missing, top-level metadata was copied, key=nodes copied the whole container, and the existing isolation test revealed a missing record. |
| `green-layout-01` | exit 0; 60 export cases passed after the initial canonical read. |
| `final-unit-01` / `final-lint-01` | interim snapshot: exit 0, 3760 passed / 442 deselected / 4 warnings, 148.91 seconds; lint passed. No source changed while these commands ran. |
| `final-typecheck-01` | exit 2; six raw JSON union attribute errors. Retained unchanged; not counted as a final pass. |
| `red-layout-container-01` | exit 1; all five non-object node containers raised AttributeError, 60 deselected. |
| `green-layout-container-01` | exit 0; 65 export cases passed with the shape guard. |
| `final-unit-02` | final snapshot: exit 0; **3765 passed, 442 deselected, 4 warnings**, 163.35 seconds. Exact command: `source /private/tmp/p6-03-env.sh; P6_ALLOW_PG=0 uv run pytest -m unit`. |
| `final-lint-02` / `final-typecheck-02` | final snapshot: both exit 0; `make lint` all checks passed and `make typecheck` 0 errors/warnings/informations, each after sourcing the same wrapper. |
| `coverage-export-final` | final snapshot: exit 0; **648 passed, 4 warnings**, 7.49 seconds. Same focused formal/export/model/catalog/subworkflow/debug suite and archived coverage config as the original final run. |
| `final-evidence-verify-01` | exit 0; 12 round manifests / 286 snapshot references match; all final owned-source fingerprints match; 85 former evidence files retain exact base bytes; validation is byte-identical to the repair base. |

The eight initial new cases cover two ordinary selected nodes and their relative coordinates/extra fields, unrelated node and viewport exclusion, complete loop expansion, a valid node key named nodes, no layout/no selected position, extra-only records and bidirectional nested layout isolation. Five further cases prove invalid node container diagnostics. All run real export behavior without mocks. The four existing React create_react_agent deprecation warnings remain visible; M1 is not repaired here. M2 output-provider/selected-Python branch suggestions and the original uncovered branches remain Minor and outside this bounded fix.

### Final coverage and provenance

Round changed executable coverage is **5/5 = 100%** in `snippet.py`; validation has zero changed executable lines this round. Cumulative Task 2 coverage against `be15c24cee82a23755a5b3221af7f9bc519586cb` is **277/292 = 94.86%**: snippet **144/149 = 96.64%**, validation **133/143 = 93.01%**. Every nonzero product-file denominator remains >=80%. Both raw coverage JSON and separately computed repair/cumulative added-line intersections are retained under `fix-round-1/`; they do not replace the former coverage evidence.

Final snippet SHA256: `b596ea20a212915305424b2afc6b20fc9027792da013ba5964a628c56b82a03e`. Validation remains `3890c4d7dd882c9366f9b084edfdc63d75b13f44a2cca506ff25d2b6ac187ad0`. The independent round runner and verifier are pre-command content-addressed snapshots. The verifier switched its expected final labels from 01 to 02 before the accepted final checks; both actual versions are retained. All 12 completed manifests record `source_changed_during_command={}`. The completed first unit run was preserved before editing either product or test sources, and no concurrent duplicate unit/coverage run was started.

Self-review checked the selected layout map, nested-copy isolation, valid key/container-name distinction, missing-position behavior and malformed-container guard. No binding/rewrite, prepare, DB/API/UI change, model cloning, Node registration/import, service start, installation or real network/LLM/DB use occurred. Guards and historical provenance retain the previously documented limits, and Task 4 still must prove selected/necessary formal configuration admission and unrelated-error isolation. Both limited independent re-reviews remain the controller's next gate.

The repair commit stages only snippet.py, the two fixture/export-test files, this report append and the new `fix-round-1/` evidence. Controller navigation/config/integrity files, review reports and the former candidate's postcommit command/result are excluded. Raw RED output, including its original whitespace, remains byte-exact. Exact repair commit invocation and its returned output are recorded after commit in round-local `commit-command.json` and `commit.log` for the subsequent controller closure commit.

The round cached `git diff --check` exits 2 only for 19 trailing-whitespace locations in the two original RED logs: `red-layout-01.log` lines 42/62/83/99, and `red-layout-container-01.log` lines 23/24/27, 96/97/100, 167/168/171, 238/239/242, 309/310/313. The product/test/report/README-only cached check passes. No installed `.git/hooks/pre-commit` was found. This round uses ordinary `git commit -m "fix(workflow): preserve canonical snippet node layouts"`; no hook installation, hook bypass or persistent configuration change is needed. The preceding original candidate's single hooksPath exception remains historical.
