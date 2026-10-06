# TC-P6-02-02 implementation report

Status: implementation and offline verification complete; independent SPEC/QUALITY review and Task 7 product-chain acceptance remain pending. Scope is Task 2 preparation only. Branch `workflow-reimp`; BASE `04fe845e58f56ea9eaebd1b5b11af98f8e71dd18`; client date 2026-10-06. No push, merge, deploy, reset, real PostgreSQL or network/LLM execution.

## Delivered behavior and frozen interfaces

`app/services/workflow/node_debug.py` implements the brief verbatim:

```python
@dataclass(frozen=True)
class PreparedNodeDebug:
    target: _DebugTarget
    selected: dict[tuple[str, int], WorkflowDefinition]
    definition_hash: str
    limits: DebugLimits

def _assemble_node_debug(
    session: Session, definition: WorkflowDefinition, *, workflow_id: str,
    node_key: str, allow_pin: bool, limits: DebugLimits, max_nesting_depth: int,
) -> tuple[PreparedNodeDebug | None, ValidationReport]: ...
def _debug_definition_hash(definition: WorkflowDefinition) -> str: ...
def _debug_prepare_response(
    prepared: PreparedNodeDebug, report: ValidationReport,
) -> DebugPrepareResponse: ...
```

Preparation checks current root existence independently from its historical saved basis; an old saved version is valid while its current ID still exists. Missing root/key raises the existing not-found family. Illegal identity or missing/broken basis produces a safe validation report. Exact saved snapshots use the existing store loader and never fall back to latest when an explicit pin is wrong. Prepare may select the highest committed related child version and synchronize effective output declarations; execute mode (`allow_pin=False`) requires explicit pins. The same child ID can retain multiple versions, and a later PUT cannot alter the detached prepared snapshots.

The host obtains related source keys from the same pure discovery used by Task 1. Related source subworkflow declarations, including terminal aliases with stale empty client outputs, are loaded for output/scope evidence; their unrelated config and nested execution closure are not constructed or validated. Actual selected child calls receive their full visited immutable execution closure and formal config/secret/capability facts. Unrelated root nodes/children remain out of the fact-loading and config-validation scope. The formal analyzer remains the only target/scope admission implementation; no full-root validate/preview/refresh path is called.

All SELECTs and provider checks are under `Session.no_autoflush`. PostgreSQL starts `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY` before fact SELECTs. Scalar root existence and child metadata projections avoid eager root-node loading. Dirty request Sessions are not flushed, committed, cleared or mutated by preparation. This function does not own or close the caller transaction; the route/composition consumer must finish and release the read transaction before later execution. No Session/client/registry is retained in `PreparedNodeDebug`.

Actual `features.timeout` is validated as a positive integer before computing `min(host_limit, draft_timeout)` through `DebugLimits.model_validate`; `model_copy` does not bypass validation. Unrelated legal feature/config incompleteness remains admissible. Selected Python config uses the unchanged sandbox admission rule on isolated copies; HTTP uses existing static URL security; LLM/React use formal config models, provider/required API-key facts, and message/prompt policy without constructors. Required root secret sources and declared actual-child secret sources reuse formal `_resolved_secrets`, discard values and return safe failure locations. Neither credentials nor raw exception messages enter DTO/issues.

Hashing performs actual finite-JSON/deepcopy preflight before hashing exactly `definition.model_dump(mode="json")` with UTF-8, sorted mappings, compact separators, preserved array order and `allow_nan=False`. It is not a sanitized substitute and does not change the DSL codec. The response maps the pure Task 1 descriptors to the full debug DTO, including absent versus explicit-null `FieldDef.default` wire behavior, warning locators and effective budgets. No host-resolved secret values are returned.

No Task 3/4 execution/recorder, Task 5 route, frontend, public engine port or DSL change was implemented.

## Actual files and approved private engineering choices

| File | Change and consumer preservation |
| --- | --- |
| `app/services/workflow/node_debug.py` | New readonly assembly, hash, response mapping and scoped capability facts. |
| `tests/unit/workflow/test_node_debug_preparation.py` | Offline parametrized cases; SQLite/request-Session/fake-PG/real cold-subprocess evidence. Owned engine disposed in `finally`. |
| `app/services/workflow/node_admission.py` | Shared original host Python policy, HTTP policy, safe locators and provider lock/check adapter. Avoids API-to-debug import cycle and duplicated security implementation. |
| `app/workflow/api.py` | Keeps original private names/signatures/exports. HTTP wrapper explicitly injects `api.validate_http_url`, preserving existing monkeypatch consumers. Provider wrapper injects original facade validator; PostgreSQL locks/expire/recheck behavior preserved. |
| `app/workflow/validation.py` | `_debug_related_node_keys` extracts exact Task 1 preliminary source discovery. Analyzer consumes it with the original scope/binding/closure rules; no second ref implementation. |
| `app/core/langgraph/builtin_tool_names.py` | Data-only canonical builtin constants outside the `tools` package initializer. No constructors/catalog loading. |
| `app/core/langgraph/tools/ask_human.py` | Uses canonical tool decorator name; original callable body/signature/object export behavior retained. |
| `app/core/langgraph/tools/duckduckgo_search.py` | Uses canonical explicit constructor name matching installed dependency default `duckduckgo_results_json`; other constructor options retained. |
| `app/services/provider_facts.py` | Original parser and exact named Provider/ModelConfig queries shared as `_load_model_rows`; debug-safe availability adapter avoids catalog enumeration on invalid references. |
| `app/services/llm/llm_store.py` | Original `load_model_config` signature, detailed `_available_refs` errors/defaults and parser export retained, delegating named-row lookup. |
| `app/services/__init__.py` | Lazy export shim prevents cold debug imports constructing unrelated legacy LLMs. Original three `__all__` names, requested object identity, normal submodule imports and unknown-name AttributeError preserved. Top-level importlib import; no in-function import statements. |

These exact extra-file choices were approved by the controller before their edits. Cost: API wrappers/shared policy extraction plus small analyzer extraction; three builtin metadata/consumer files; pure provider facts plus legacy store/root services shim. Rollback must restore each corresponding original consumer along with the shared extraction. No change to `provider_service.py`, `llm/__init__.py`, registry/service initialization or old runtime tool-resolution behavior.

[AST/interface audit](interface-and-extraction-audit.json), generated by [audit script](source-audit.py.txt), verifies 168 existing engine public signatures unchanged, exact original Python/locator AST, HTTP AST except injected validator, original provider lock/refresh branch, original model-ref parser/query statements/detailed listing, exact source-discovery AST, builtin body/signature/default metadata, engine dependency direction and top-level imports. Frozen DSL/models/ports/registry/graph_builder/store/provider facade and old LLM-store tests are byte-identical to BASE. Product source SHA/bytes are included in that audit and every invocation manifest.

Cold-import verification uses independent Python processes with real installed imports and factory spies, not fake `sys.modules`. It proves importing debug constructs no ChatOpenAI/DuckDuckGo/tool capabilities and does not import legacy LLM registry/service, runtime tools package or `app.main`. Separate public export tests prove identity/discovery/unknown-name/submodule compatibility and exercise the shim in the coverage process. Existing provider facade monkeypatch regression remains green.

## Tool facts boundary and mandatory Task 4/5 handoff

Static builtin names are checked against the shared real catalog names. Any nonexistent static bare name is rejected, even when a valid builtin also appears; the current legacy main resolver can silently omit unknown names, so preparation does not claim that resolver proves this. Namespaced MCP names and explicit `mcp_servers` query only the relevant configured `McpServerConfig` rows for existence, enabled state, transport shape and required environment facts through the existing pure `MCPServerSpec`/`build_connection`. No `load_mcp_servers`, `build_tool_catalog`, `get_mcp_tools`, runtime resolver or client construction is used. Remote advertised tool names, remote reachability and actual availability remain execution-time external facts.

`_tool_facts` distinguishes original `inputs.tools` expressions using formal `extract_ref_paths`; dynamic values are not guessed/evaluated during preparation. It checks only knowable explicitly configured server facts. Reusable private seam:

```python
_resolved_tool_facts(
    session: Session, tool_names: Any, mcp_server_names: list[str],
    *, path: tuple[str, ...],
) -> list[ValidationIssue]
```

`tool_names` is the already resolved literal value: `None` or a list of nonempty strings. Expressions appearing inside resolved strings are treated literally and never evaluated again. Missing tools without configured servers, malformed values, unknown bare names and unavailable server configs produce safe `NODE_POLICY_INVALID` issues. `path` identifies the selected root node, e.g. `("definition", "nodes", "0")`; original config model supplies `mcp_server_names`.

Task 4 must first perform pure pre-resolution of the selected root React bindings, obtaining its actual tools value. Task 5 must consume that result and call this seam in the **same execute readonly fact transaction**, before releasing the Session and submitting the worker. `_prepare_node_debug_execution` and `_execute_node_debug` do not receive Session; do not hold a transaction into either executor or solve this by adding Session to frozen NodeDeps/public ports. This private consumer adaptation was explicitly approved/ledgered by the controller. Actual child tools that depend on future child-node results cannot be known at preparation; preserve formal runtime evaluation/resolution, while validating their static names and known configured facts now. No Task 4/5 implementation was added.

Other consumer prerequisites: build DebugContext bindings with `exclude_unset=True`; serialize the full Debug DTO to preserve absent/default:null; `Prepared.selected` includes source-only evidence and is not itself the execution closure. Build only the selected target's actual child execution registry with Task 1's existing closure semantics. Execute reruns assembly against exact explicit pins/current facts even if hashes match, never trusts a prior prepare fact cache, releases its transaction before work, and uses the prepared definition/hash/limits rather than the mutable input. Definitions retained by dataclass fields are detached deep copies; the frozen dataclass does not recursively freeze their Pydantic objects.

## RED/GREEN and immutable evidence

The [runner](runner.py.txt) snapshots full source bytes **before** every app/test/check invocation: all app/tests Python sources, Makefile, pyproject, wrapper/guard hashes, installed DDG default metadata and runner/probe/audit source texts. Each `.command.json` records exact argv/cwd/BASE/exit/timestamps/source SHA/bytes/content-addressed snapshot. Each `.log` is unedited raw merged output. [commands.md](../commands.md) labels every invocation. Historical failure snapshots remain retained; no synthetic reconstructed RED or overwritten log.

| Evidence | Actual result and interpretation |
| --- | --- |
| [red-01](red-01.log) → [green-01](green-01.log) | 16 behavioral failures on missing assembly/hash/response → 16 passed. |
| [red-02](red-02.log) | 14 failed/255 passed: actual timeout admission, empty tools, old API URL monkeypatch regression; one terminal fixture ambiguity corrected to its real output declaration. |
| [red-03](red-03.log), [red-04](red-04.log) | 1 failed/46 passed then 2 failed/47 passed: already-resolved literal tools and selected required-secret behavior. |
| [red-cold-import](red-cold-import.log) → [focused-03](focused-03.log) | 2 failed/49 deselected: real unrelated model construction and invalid provider catalog enumeration → 531 passed/1 warning after approved pure/lazy extraction. |
| [red-portable-02](red-portable-02.log) → [green-portable](green-portable.log) | 2 FileNotFoundError behavioral failures in modeled checkout without private wrapper → 2 real cold probes passed after direct `sys.executable -c` child invocation. Guard/environment inherited from outer runner; committed tests no longer require private wrapper file. |

Failures **not** counted as TDD RED/GREEN: [green-02](green-02.log) exit4 referenced nonexistent test file and collected no tests; [focused-01](focused-01.log) exit2 dotted-package coverage collection triggered third-party MCP/Pydantic import failure, changed to `--cov=app` without product fix; [red-portable](red-portable.log) exit4 probe replaced generic `Popen` with a function and broke third-party type annotation, corrected the probe to a subclass; [typecheck-01](typecheck-01.log) exit2 typed loop DTO/set-seed mismatches corrected; [final-lint](final-lint.log) exit2 new-test docstrings/subprocess lint corrected; [final-lint-03](final-lint-03.log) exit2 unused test expression corrected. Complete tracebacks/source bytes are retained. Earlier final-named runs are intermediate snapshots when later compatibility/portability fixes changed test source; they are not substituted for final acceptance.

Final environment: `P6_ALLOW_PG=0`, full offline wrapper (APP_ENV=test, disabled Langfuse tracing, UV_NO_SYNC/UV_OFFLINE, cached tokenizer), no `app.main` import. [guard smoke](guard-smoke.log) proves forbidden DNS/socket calls fail. Wrapper SHA256 `c06ee5ebb1d0e2c14aa094c76d37035a3110c573a07ca0e025f3a207186f7a20`; guard SHA256 `1cdd60b0516b260a713f8adaab2784c50cb67da1852b4ba263c23373efe999fe`; full bytes [wrapper](wrapper.py.txt)/[guard](guard.py.txt). No installation/download occurred.

## Final stable gates and coverage

All following gates use identical 340-source manifests and current product/test bytes, verified in [source-integrity.json](source-integrity.json). Every argv starts `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh`; see each record for complete arguments.

| Gate | Final evidence | Result |
| --- | --- | --- |
| Task 2/Task 1/API validation/publish/version/security/MCP/provider regressions with coverage | [final-focused-04](final-focused-04.log), [argv/source](final-focused-04.command.json) | 532 passed, 1 summary warning, 27.58s; raw warnings retained. |
| Full required unit | [final-unit-03](final-unit-03.log), [argv/source](final-unit-03.command.json) | 3338 passed, 418 deselected, 147.07s; no warning summary or raw ResourceWarning. |
| `make lint` | [final-lint-05](final-lint-05.log) | exit0, all checks passed. |
| `make typecheck` | [final-typecheck-05](final-typecheck-05.log) | exit0, 0 errors/0 warnings. |
| `uv run python -m compileall -q app` | [final-compile-02](final-compile-02.log) | exit0. |
| Frozen signatures/old extraction audit | [final-extraction-audit](final-extraction-audit.log) | exit0, all audit assertions passed. |
| Meaningful added executable-line coverage | [final-coverage-audit](final-coverage-audit.log), [line mapping](added-line-coverage.json) | 334/355 = **94.08%**; each affected file ≥80%. |

Coverage comes from [final-focused-04-coverage.json](final-focused-04-coverage.json). The exact denominator is BASE diff-added lines intersected with coverage executable/missing statement lines; new modules include moved shared code in full. It excludes tests/untouched lines, not hard-to-cover new code. File SHA256, covered/missing line numbers and denominators are in the mapping.

| File | Covered added executable lines |
| --- | --- |
| services lazy exports | 10/10 |
| legacy llm_store delegations | 2/2 |
| pure provider facts | 16/17 |
| shared node admission | 64/69 |
| node debug preparation | 217/230 |
| original API wrappers | 5/5 |
| shared discovery extraction | 13/15 |
| builtin metadata / ask_human / DDG consumer | 3/3, 2/2, 2/2 |

Remaining uncovered statements are disclosed, chiefly alternate malformed traversal/config failure branches, safe warning conversion and PostgreSQL shared API locking branch. Fake-PG transaction ordering is covered; a real server read-only/write-rejection proof is intentionally NOT_RUN here and mandatory in Task 7.

## Warnings, limitations and review handoff

Final focused has one captured `ResourceWarning` at the existing `test_load_model_config_missing_raises_listing_available` plus five additional raw GC ResourceWarnings (six unclosed-database occurrences total). No warning was filtered or silenced. New Task 2 SQLite fixture closes Session and disposes its owned engine in `finally`. [warning-origin](warning-origin.log) runs only the byte-unchanged legacy `test_llm_store.py` (26 passed), then forces GC with tracemalloc: it independently reproduces unclosed sqlite connections, with allocation traces through SQLAlchemy's fixture-created engines. That legacy fixture closes the Session but never disposes its engine; no Task 2 fixture is loaded in this probe. The original fixture and resources were not expanded/changed to silence it. This is an existing fixture lifecycle warning, not a failed readonly assertion; independent reviewers should assess the warning evidence and acceptance impact. The full unit gate's exact warning outcome is recorded separately, never inferred from focused.

SQL/request spies prove no add/delete/flush/commit/write-port/audit/mirror/registry/cache/pool mutations, preserve dirty Session state and input definitions, and trap node/model/tool factories plus refresh/preview/bridge construction. SQLite/fake-PG evidence cannot certify a live deployment transaction/connection implementation; Task 7 must do the authorized isolated PG product-chain proof. Remote MCP facts and future dynamic child tool names remain formal runtime facts. This report does not declare those later tasks complete.

No database transaction is rolled back/committed by this helper: consumer transaction lifecycle is deliberately a Task 5 obligation. A prepared frozen dataclass is a request-local snapshot container, not a public persistence/cache mechanism. No performance claim beyond recorded offline suite timings and scoped filtered SQL is made. No frontend or end-to-end runtime test was appropriate to this card.

Reviewers should check exact scoped loads, output pin terminal aliases, cold import/lazy identity behavior, old API monkeypatch/lock compatibility, hash/DTO absent-default distinction, positive timeout handling, zero write/factory spies and the Task 4/5 `_resolved_tool_facts` adaptation. All failures and intermediate gate histories are retained for independent inspection.
