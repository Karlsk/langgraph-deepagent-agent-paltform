# TC-P6-03-03 implementation report

Status: implemented, final same-source gates passed, **uncommitted candidate awaiting controller-owned independent SPEC/QUALITY review**. This report covers Task3 only. Task4 model admission and full P6-03 product acceptance remain later gates.

Baseline: `fd9f1e56f95a3abb97f8ddf31b737038fb18ec69`, existing `workflow-reimp` checkout. Task1 and Task2 handoffs, CLOSED P6-03 EXP, full CONTRACT-v2 and target spec were consumed. Task2 layout source remains `ui_layout.nodes`; exported/imported `snippet.layout` remains flat. No worktree, subagent, registry or Node runtime execution, service, install, network/LLM/DB call, API/UI implementation, push/merge/deploy/reset was initiated.

## Implementation and behavioral scope

| Task3 requirement | Implementation and real behavioral evidence |
| --- | --- |
| Frozen interfaces and result types | Private `_rewrite_snippet_value`, frozen `_SnippetImportScope`/`_SnippetPrepareResult`, `_validate_snippet_import`, `_prepare_snippet` match the brief. Existing public declaration ASTs and old `rewrite_ref_paths` are unchanged. |
| One full-path rewrite | Structural node/body/edge/layout mapping is separate from an original complete reference-path table. Every actual runtime ref performs one lookup; a binding to an existing node is never renamed a second time. Formal parsing/extraction is reused, escape tokens preserve original bytes. Only node inputs, subflow mapping, loop items/while/exit_when and retained condition operands change; code, static config, defaults, label and namespace lookalikes remain literal. |
| Deterministic key allocation | Target and all original snippet keys are reserved before suffix choice. `_copy`, `_copy_2`, etc. skip collisions deterministically and trim the prefix to the 128-character limit. Real structural endpoints and flat selected layout keys use the mapping. |
| Explicit dependencies and bindings | Actual formal sites rebuild distinct complete paths and relative uses. Metadata pathset must exactly match, while metadata types/fields/uses never authorize reads. Duplicate, surplus and generated sources, and targets among newly copied nodes reject. Parent/child paths bind independently. Missing reads return no patch and never infer a target by same name or inspect that unresolved same-name provider's child facts. |
| Original universal shape before redirection | New declaration-independent `_ref_shape_issue` is used by both formal checking and snippet discovery. Impossible roots/lengths/nodes namespace/unknown sys keys reject before a binding could launder them. Formal codes are preserved: REF_NOT_FOUND or REF_DEPTH_EXCEEDED; malformed syntax remains extractor REF_INVALID. No source declarations, kind or types are inferred. Valid nested task input, config/secrets suffixes and free meta tolerance are retained. |
| Actual component parsing and real candidate | The target parses the actual WorkflowDefinition annotations/FieldInfo, checking required components, ID and duplicate keys while allowing the ordinary empty editing state. The complete candidate retains real entry and all nodes/edges; no fake entry/node/edge, repaired source graph, full validate/filter classification or uniform downgrade by code exists. Required target fields missing or malformed return issues instead of exceptions. |
| Cause-based classification | Internal copied references are proved against real retained components. Downstream, disconnected, conditional bypass, cross-body and ambiguous-cycle internal reads block. Actual target entry/wiring/ordinary upstream reachability incompleteness is draft. Malformed endpoints, actual path/type/blackbox/loop scope and relevant provider contracts block even when another read at the same template site is unresolved. Exact `(site, redirected path)` distinguishes same-site shapes. |
| Necessary pure rules | Formal Python/ports/loop/subflow/ref/type/declaration/memory/secrets rules are reused. A actually used chat history memory rule or too-deep declaration blocks; unrelated existing semantic incompleteness stays draft. Unrelated deep declaration metadata is capped at the existing descriptor depth so it cannot crash projection; it never certifies an actually used deep declaration. |
| Child facts, limits and isolation | Prep never upgrades a child pin. Selected/necessary child snapshots and target ID are included in depth/count/cycle proofs and bounded closure. Only selected immutable outputs are synchronized. Raw target/snippet/context remain isolated; existing/defaulted model dumps do not replace canonical raw hashing. Candidate/snippet/closure capacities precede expensive proof. |
| Variables and raw hashes | Variables are collected once from the target candidate with new patch node entries excluded; defaults, config/secret values and host env names are omitted. Hashes use original canonical finite JSON, preserving array order and missing/default presence. Fixed target hash asserted: `8238da44894135ce990c8e1c7f5d585dca467f2bad09bb51856bed480ea096fd`. |

Owned paths are the four product files `snippet.py`, `validation.py`, `value_resolver.py`, `topology.py`; two new prepare/rewrite test files; this Task3 evidence directory; and the workspace report. Root-owned controller evidence is excluded. No model, exception family, Phase or public contract changes were made.

## Private reuse and default compatibility

`_analyze_topology(..., component_sources=False)` has a default-off private component mode. Only snippet-internal proof enables it: real retained round edges provide real indegree-zero component sources and their reachable producers. It reuses `_round_facts`, `_join_regions`, `_guarantees` and body facts; it does not clone the guarantee algorithm. The actual candidate and formal SAVE/PUBLISH/RUN keep actual-entry activation. A copied valid A→B chain can therefore be prepared on an empty target while the real missing entry/upstream diagnosis remains draft. Disconnected/conditional/cycle/body counterparts block. An existing formal entry in a fanout arm cannot activate its old unreachable split or create an AND guarantee. These real comparison tests are included, and existing topology/formal suites pass with default calls.

`_check_ref_site`, `_check_typed_root` and `_check_node_ref` gain only private `check_visibility=True` defaults. Binding shape/type checks use the same rules without ordinary candidate reachability, then classify the actual `_check_visibility` result by body/cycle/self cause. Original formal defaults retain their behavior. `_snippet_closure_capacity` gains `allow_pin=True` and `needed_keys=None` defaults so preparation explicitly fixes pins and needed facts without altering export behavior. `_ref_shape_issue` extracts only existing declaration-independent formal shape checks; it retains nonexistent-node lookup ordering in formal checks and adds no source declaration restrictions.

Mandatory controller boundaries are `../controller/config-admission-boundary.md` and `../controller/snippet-component-proof-boundary.md`. Task3 does not import LLM/HTTP/React Node configuration modules or clone their models. The necessary pure contracts above run now; **Task4 must still perform selected/necessary formal configuration-model admission and prove unrelated-error isolation**. The controller's original-source shape ruling is implemented with the shared seam and covered by the last RED/GREEN round.

## TDD and command record

Every row has its original raw `.log` and `.command.json` beside this report. Each runner archives a complete configured before-source inventory, exact argv/cwd/exit and trusted runtime binary fingerprints, then records any source drift. All completed commands have `source_changed_during_command={}`. Raw outputs and all earlier snapshots are preserved byte-for-byte.

| Archive label | Actual result and meaning |
| --- | --- |
| `red-prepare-rewrite-01` | exit 2; 0 collected / 2 import errors: both new interfaces absent. Exact prescribed prepare/rewrite pytest command with `-m unit -v`. |
| `green-rewrite-01` | exit 0; 6 rewrite cases passed. |
| `green-prepare-01` | exit 0; 32 prepare cases passed. |
| `interim-lint-01` / `interim-typecheck-01` | lint exit 2, two new unused imports; removed. Typecheck exit 0. The raw failed lint output remains. |
| `red-same-site-target-shape-01` | exit 1; 3 failed / 30 passed: unresolved same-site read hid invalid filled binding, copied node accepted as target, missing required target entry escaped as exception. |
| `green-same-site-target-shape-01` | exit 0; 39 prepare/rewrite cases passed. |
| `red-needed-scope-01` | exit 1; 3 failed / 35 passed: missing original read inspected same-name unavailable child, copied nodes appeared as target variables, used deep target declaration was draft. |
| `green-needed-scope-01` | exit 0; 44 cases passed. |
| `red-memory-rule-01` | exit 1; 1 failed / 51 passed. **Invalid fixture diagnostic, not product RED**: nonexistent `window_size` made the target DSL invalid. Original output remains unchanged. |
| `red-memory-rule-02` | exit 1; 1 failed / 51 deselected: corrected real `window=0` fixture showed actually used history memory violation was draft. |
| `red-deep-metadata-01` | exit 1; 1 failed / 52 deselected: unused depth-5 declaration escaped via metadata descriptor validation. |
| `green-memory-metadata-01` | exit 0; 59 prepare/rewrite cases passed after memory/declaration/metadata fixes. |
| `coverage-final-01` | prior source only: exit 0; 728 passed in 4.35s. Retained `coverage-final.json` and `changed-line-coverage.json` (376/394) are historical, not the final acceptance denominator. |
| `final-unit-01` / `final-lint-01` / `final-typecheck-01` | prior source before original-shape seam: unit exit 0; 3824 passed / 442 deselected / 4 existing warnings,147.21s; both static gates exit 0. No source edits were made until this full run finished. |
| `red-original-ref-shape-01` | exit 1; 9 failed / 2 passed / 52 deselected: six impossible originals had wrong REF_INVALID and three universal sys/state shapes were laundered. |
| `green-original-ref-shape-01` | exit 0; 293 prepare/rewrite/formal refs/resolver cases passed. |
| `final-unit-02` | final current source: exit 0; 3834 passed, 442 deselected, 4 warnings in 177.19s (0:02:57). |
| `final-lint-02` / `final-typecheck-02` | final current source: both exit 0; all lint checks passed, pyright 0 errors / 0 warnings / 0 informations. |
| `coverage-final-02` | final current source: exit 0; 738 targeted tests passed in 5.42s, no warnings; four whole-file coverage results 98% / 95% / 94% / 100%. |
| `final-evidence-verify-01` | exit 0; completed manifests/snapshot references/current source matches and historical evidence byte preservation are verified in `final-integrity.json`. |

Final unit command is `source /private/tmp/p6-03-env.sh; P6_ALLOW_PG=0 uv run pytest -m unit`; final lint/typecheck are `make lint` and `make typecheck` after that wrapper. All use `P6_ALLOW_PG=0`, existing dependency environment and offline/sandbox guards. No Node/client/registry execution occurs. The targeted coverage run includes new prepare/rewrite plus export/models/topology/resolver/validation/refs/catalog/chat-catalog/subworkflow/node-debug regressions. Commands were run once for each actual source snapshot, without rerunning passing suites merely for more evidence. Formatting commands do not replace behavioral verification.

## Final changed-executable coverage and exact provenance

Denominator is the intersection of added/modified lines from `git diff --unified=0 BASE -- <productfile>` with coverage's executed-or-missing statement lines. Deleted lines, comments, whitespace and tests do not inflate it. Existing public code is covered by regressions but only changed executable product lines count here. Raw final JSON: `coverage-final-02.json`; computed line lists: `changed-line-coverage-final.json`.

| File | Covered / changed executable | Percentage |
| --- | ---: | ---: |
| app/workflow/snippet.py | 182/182 | 100.00% |
| app/workflow/topology.py | 7/7 | 100.00% |
| app/workflow/validation.py | 211/229 | 92.14% |
| app/workflow/value_resolver.py | 21/21 | 100.00% |
| total | 421/439 | 95.90% |

Every nonzero product-file denominator and total exceed 80%. The uncovered validation lines are 1394,1432,2400,2410,2411,2416,2419,2474,2534,2625,2626,2665–2668,2678,2679,2686. They are declaration-independent/formal defensive fallbacks, direct-private invalid component exits already preflighted by prepare, while cursor catalog exclusion, malformed-site fallback after actual scanning, while-item duplicate safeguard, and old existing-target ref/conditional draft projection branches. No complete coverage claim is made; these locations remain explicit review material rather than duplicated implementation-mirroring tests.

Final before-source snapshot reference is `coverage-final-02.command.json`; the other three final manifests contain identical hashes for all six owned product/test files. Exact contents live in content-addressed `sources/<sha256>.txt`.

| Owned source | SHA256 / content-addressed snapshot |
| --- | --- |
| `app/workflow/snippet.py` | `d307a5f52e33f7c225fae016e60a8187d94457312223d0cec472cce22ebc1a66` / `sources/d307a5f52e33f7c225fae016e60a8187d94457312223d0cec472cce22ebc1a66.txt` |
| `app/workflow/validation.py` | `b12dc711a5d55343dc1a669d7b2eed9ebf88f607e5104b59f3ce17c2a2fb3b6f` / `sources/b12dc711a5d55343dc1a669d7b2eed9ebf88f607e5104b59f3ce17c2a2fb3b6f.txt` |
| `app/workflow/value_resolver.py` | `862f431318e5fe9c2bbecf4ffd00ac1619b9c7254fa794cf3ff90398bcf12606` / `sources/862f431318e5fe9c2bbecf4ffd00ac1619b9c7254fa794cf3ff90398bcf12606.txt` |
| `app/workflow/topology.py` | `de48a8b95bbb062b6406386377f206df8cef23799d97e42ad38813dc1ad9d10e` / `sources/de48a8b95bbb062b6406386377f206df8cef23799d97e42ad38813dc1ad9d10e.txt` |
| `tests/unit/workflow/test_snippet_prepare.py` | `0e6dc001c6c269db22372d71b5225b3b31b3ec1b49b1efd6b8f42a76ce85aeca` / `sources/0e6dc001c6c269db22372d71b5225b3b31b3ec1b49b1efd6b8f42a76ce85aeca.txt` |
| `tests/unit/workflow/test_snippet_rewrite.py` | `9618ae5baabd522daf82778e7c80d5bd681a6e1691d314a459a5f97528c21797` / `sources/9618ae5baabd522daf82778e7c80d5bd681a6e1691d314a459a5f97528c21797.txt` |

The offline wrapper is `sources/3da487d688362a505197a8e98da103cbf8e369627eb06f428fa8b514fde43b14.txt`, Task3 runner `sources/2fbeef50b897d4d162ef6ac27f0118d066653aeb8a936706a4e243acae64553b.txt`, coverage config `sources/21748667b76edf7f6243872639ded589b6d125ca642a2bb6a7eac30aeb063c62.txt`. Original missing-file records in earlier inventories remain intact. `final-integrity.json` records all completed raw-log hashes, original snapshot references, exact current owned hashes, public AST names, prior-evidence hashes and coverage total. The verifier itself is archived before its command; it permits only its own pending manifest during execution and all final acceptance commands must already be complete.

## Self-review, limitations and handoff

Self-review checked namespace/raw escape preservation, reservation collision logic, explicit pathset authority, original universal-shape validity, same-site `(location,path)` distinction, real local component sources versus real target entry, inactive old fanout defaults, conditional bypass, cross-body/cycle constraints, fixed pins, needed child proof, metadata projection depth, used-history memory, raw hash presence/order, and nonmutation. No fake graph, full-root-validation/filter pipeline, code-wide draft downgrade, config clone or Node runtime import was introduced. All old public declaration ASTs and the old resolver body are byte-equivalent at AST level; actual regression suites additionally check behavior.

The four full-unit warnings are existing React `create_react_agent` deprecations. Task2 M1 warnings/M2 suggestions and Task0/1 provenance/guard limits remain for final assessment; they are not repaired or generalized here. Counts/depth guard tests do not establish RSS/SLO performance or hostile-input complete sandbox guarantees. No HTTP delivery, DB transaction/locking/apply, browser/UI acceptance or selected Node formal model admission is claimed.

Independent SPEC and QUALITY seats are the next controller gate and must explicitly inspect the private component mode/default semantics and same-site target-shape distinction. Product/test/evidence bytes freeze at this report. No paths are staged and no commit is made before those gates; Step7's requested commit is `feat(workflow): prepare bound snippet patches`. No installed `.git/hooks/pre-commit` was found; no hooks or persistent git config changed. Any later hook handling must be reported before action. Raw log whitespace is preserved even if a future all-evidence diff check flags it. Only the six owned product/test paths and Task3 evidence may later be staged; root-owned controller documents are excluded.
