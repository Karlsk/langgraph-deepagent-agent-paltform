# TC-P6-03-01 implementation report

Status: implementation DONE, awaiting controller-owned independent SPEC/QUALITY review.
Baseline: `2580835d921a6ae5ef2a7ba2862d43a6e3cda111` on the authorized current `workflow-reimp` branch.
Authority: full CONTRACT-v2 v2.6.3, spec-p6-03 §3/§6 and TC-P6-03-01, approved plan
`effdf1b7`, task brief/handoff/global constraints, AGENTS.md, and actual CLOSED EXP-P6-03.
The installed RDP/TDD/SDD implementer, systematic-debugging and verification workflows
were followed; no subagents or reviewers were dispatched by the implementer.

## Implementation and scope

- Added pure `app/workflow/snippet_models.py`: JsonObject is exactly `dict[str, JsonValue]`;
  shared snippet/dependency/shape/binding/limits/patch/notice/variable/omitted-edge models
  reuse the existing Node, Edge, FieldDef and FieldType classes. Source is informational.
  New envelopes forbid extra keys. Format/schema are literal; version and positive
  capacities are strict integers; reference segments are strict nonempty strings.
- Snippet components reject empty/duplicate/invalid/over-128 original node keys,
  external/END edge endpoints, unrelated layout records and nonnumeric/nonfinite x/y.
  Three-level FieldDef/shape declaration depth is independent of the injected JSON
  depth capacity. Large finite JSON integer coordinates avoid float conversion overflow.
- Added `_snippet_wire(value: BaseModel | JsonValue) -> JsonValue`, a complete isolated
  projection without include/exclude arguments. It removes only undeclared defaults on
  actual FieldDef models, recursively; absent/default=null/falsy/default container values
  remain distinguishable. Opaque JSON config mappings retain their contents.
  New model response serialization applies the same presence rule. Typed validation and
  serialization JSON Schemas retain Node/FieldDef/shape contracts through model validators.
- Added host `app/schemas/workflow_snippet.py`: exact export/prepare request/response fields.
  Input definition/snippet remain isolated raw JSON, preserving declaration presence for
  the later canonical hash. Empty target nodes/entry are accepted without dummy components.
  Export node_keys rejects empty, duplicate, END and coerced segments. Metadata contains
  no defaults, values or host env/provider sources; unknown type is null and loop_key
  defaults null. Hash response strings have the canonical SHA256 shape.
- Existing validation.py changed only by six approved SNIPPET ISSUE_CODES. Ordinary DSL
  model_dump, FieldDef, public APIs, Phase, exception family and dependency direction
  remain unchanged. No Task 2–6 transformation, source/import semantic validation, hashing
  service, HTTP routes/decoding, runtime/DB/frontend or node business was implemented.

## TDD and failure evidence

Every backend command's `.command.json` contains exact cwd/argv/actual exit and contemporaneous
content-addressed sources. Corresponding `.log` is complete raw combined stdout/stderr;
all observed source-change checks are empty. Evidence is in this directory.

| Command record | Actual result | Interpretation |
| --- | --- | --- |
| red-models-01 | exit 2, missing new `app.schemas.workflow_snippet` at collection | Expected product-module RED before either new model file existed; not an environment/dependency failure |
| green-models-01 | exit 0, 77 passed | Initial actual product GREEN |
| coverage-models-01 | exit 1, 77 passed /1 failed /1 coverage warning | New self-review regression caught serialization JSON Schema degrading SnippetDocument to generic object; include/source harness warning also retained |
| schema-probe-01 | exit 0 | Actual schema showed SnippetDocument `{additionalProperties:true,type:object}` without properties |
| coverage-models-02 | exit 0, 78 passed, no warning | New schema hook fixed only the new model wrapper chain; source/include coverage config corrected |
| red-integer-layout-01 | exit 1, 1 failed /78 deselected | Native OverflowError from math.isfinite on a large finite JSON integer; actual RED retained before targeted fix |
| coverage-models-final | exit 0, 79 passed, no warning | Final GREEN and coverage, including both validation and serialization schema modes |
| final-lint-01 /final-typecheck-01 | exit 0 /0 | Initial checks before final coordinate fix, retained as historical checks |
| final-unit-01 | exit 0, 3700 passed /442 deselected /4 warnings, 170.87s | Full required unit gate on final sources |
| final-lint-02 | exit 0, all checks passed | Final full lint gate |
| final-typecheck-02 | exit 0, 0 errors /0 warnings /0 informations | Final full type gate |

Core exact commands inside each recorded bash argv:

```bash
source /private/tmp/p6-03-env.sh; P6_ALLOW_PG=0 uv run pytest tests/unit/workflow/test_snippet_models.py -m unit -v
source /private/tmp/p6-03-env.sh; P6_ALLOW_PG=0 uv run pytest tests/unit/workflow/test_snippet_models.py -m unit -v --cov --cov-config=/private/tmp/p6-03-task1-coverage.ini --cov-report=term-missing --cov-report=json:docs/changelog/workflow-reimp/evidence/p6-03/task-1/coverage-models-final.json
source /private/tmp/p6-03-env.sh; P6_ALLOW_PG=0 uv run pytest -m unit
source /private/tmp/p6-03-env.sh; P6_ALLOW_PG=0 make lint
source /private/tmp/p6-03-env.sh; P6_ALLOW_PG=0 make typecheck
```

The full exact runner argv and cwd for each distinct label are in the named manifests.
`evidence-integrity.json` verifies all source references and that the final coverage,
unit, lint, typecheck commands use the same current four owned product/test sources.
The repaired wrapper, guards, trusted executable inventory, isolated-worker bootstrap,
refusal smokes and installed recipe probes were archived unchanged before every run.
The task-local runner changes only output destination/baseline/owned source inventory
and absent-file recording; CLOSED EXP archived bytes were not changed.

## Coverage

`coverage-models-final.json` is the final focused real coverage.py data.
`changed-line-coverage.json` intersects baseline-to-final added lines with the measured
executable statement set, recording per-file/current source fingerprints and missing lines.

| Changed product file | Changed executable statements | Covered | Coverage |
| --- | ---: | ---: | ---: |
| app/workflow/snippet_models.py | 132 | 132 | 100% |
| app/schemas/workflow_snippet.py | 36 | 36 | 100% |
| app/workflow/validation.py | 0 | 0 | N/A; six new frozenset literal lines |
| Total | 168 | 168 | 100% |

The six code membership entries are exercised by the real ISSUE_CODES assertion.
Unchanged validation.py has only 16% coverage in this focused model run; its full old
statement denominator is not substituted for the current card's changed-line gate.
No changed executable statements are untested. No frontend product file changed.

## Self-review

Read the final four-file diff against the card and exact model fields. Checked the pure
import whitelist (DSL/Pydantic/stdlib), existing DSL class identities, ordinary dump
absence characterization and unchanged Phase values. Mutation cases protect missing
presence handling, null/falsy filtering, key truncation, field-depth conflation, config
projection, coercive version/limits, edge leakage, layout number handling, extra values
in dependency descriptions, raw-object normalization and response schema degradation.
Actual JSON encode/reparse validates declaration semantics, rather than duplicating the
Task 0 serializer or inspecting a mock. Source `git diff --check` passed. The full staged
`git diff --cached --check` exited 2 solely for two trailing-whitespace lines in the
original pytest RED traceback log; exact argv/exit/raw output are retained in
`cached-diff-check.metadata.json`/`.log`. Raw evidence is deliberately not normalized.
No installed `.git/hooks/pre-commit` was present; no hook was installed or bypassed.

Self-review found and fixed two new-model defects: schema degradation beneath an
`after` validator (real failure and schema probe retained) and float conversion overflow
on finite integer coordinates (real RED retained). No public contract/range changes or
legacy cleanups were needed. The response schema hook operates solely on copied schema
wrapper dictionaries and does not mutate the original DSL model schemas.

## Warnings and boundaries

The full unit run retains four existing LangGraphDeprecatedSinceV10 warnings from
`app/workflow/nodes/react_node.py:132`: existing fake React execution tests use
create_react_agent, which the installed package deprecates. No new final focused/lint/type
warnings occurred. The earlier include-ignored coverage warning remains in its failed
historical command; it was addressed only in the task-local coverage configuration.

Tests used the repaired offline wrapper with P6_ALLOW_PG=0, APP_ENV=test,
LANGFUSE_TRACING_ENABLED=false, UV_OFFLINE=1 and UV_NO_SYNC=1. No network/real LLM/DB,
app.main/service startup or package installation was requested. No private DSN or private
environment content was read/copied. Full unit tests may import their usual host modules;
this is not application startup. The inherited ordinary-I/O guard/sentinel independence,
historical first-smoke provenance and frontend test-source coverage limitations remain
as documented in Task 0; this task does not claim to close them.

This card checks the component/model boundary and full response projection. Actual
request-stream bytes/duplicate JSON keys/Unicode/global finite-number/JSON depth enforcement,
raw hash computation, semantic source/binding/dependency proof, ready-state derivation and
full `{code,message,data}` HTTP delivery are explicitly later tasks. `_snippet_wire`
and new response delivery are complete projections; arbitrary nested include/exclude
selector compatibility is not introduced as a new capability. Ordinary DSL serializers
and the P6-02 selector serializer were untouched.

Only the four explicit code/test paths and this task's evidence/report are staged.
Controller/reviews/navigation/approval/other-task files are not staged. No push/merge,
reset/deployment or data cleanup is performed. Controller independent review remains next.
