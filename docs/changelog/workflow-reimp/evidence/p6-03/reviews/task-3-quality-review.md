### Spec Compliance

- ❌ Issues found: Task 3 is not yet compliant with CONTRACT-v2 §4.5/§4.18 and spec §4.5. A missing original read can conceal an invalid submitted binding after two paths collapse to one rewritten path (`app/workflow/validation.py:2517`, `:2544`, `:2629`). An invalid Answer marker on a newly copied node is also classified as editable draft (`app/workflow/validation.py:2601`). Both are concrete classification/identity defects, described below.
- ⚠️ Cannot verify from this task: Task4 formal LLM/HTTP/React configuration-model/static host admission, actual HTTP status/envelopes/streaming byte limits, consistent committed DB facts/caller transaction ownership, frontend atomic apply and final product-chain execution. These remain explicitly deferred by `docs/changelog/workflow-reimp/evidence/p6-03/controller/config-admission-boundary.md:3` and `spec-p6-03-snippet-copy-paste.md:274`; Task3 unit evidence is not full P6-03 acceptance.
- Scope: baseline `fd9f1e56f95a3abb97f8ddf31b737038fb18ec69`; intentionally frozen **uncommitted** candidate identity `bc2b625532047c423b9d3d000eec97c4b43be2c7078f861ac5a51b321744e0ce`. The 2,311,972-byte, 113-file package SHA-256 is `9ddce115108139f5ca053ee9ce829cd5c2d592b581334953d4f3531ed2a7b9f3`. Review-before-commit follows approved Step7; lack of a candidate commit is not a finding.

### Strengths

- `app/workflow/value_resolver.py:162` performs one lookup per original complete path and preserves escaped match bytes. `app/workflow/snippet.py:390` separately rewrites only declared runtime value positions and structural node/body/edge/layout keys. Tests at `tests/unit/workflow/test_snippet_rewrite.py:12` and `tests/unit/workflow/test_snippet_prepare.py:165` exercise actual one-pass behavior, including binding to the existing same-named target node.
- `app/workflow/snippet.py:371` reserves target keys and every original key before allocating suffixes; `tests/unit/workflow/test_snippet_prepare.py:198` verifies skipped suffixes and the 128-character limit. Raw hashing at `snippet.py:307` is independent of model defaults; `test_snippet_prepare.py:275` checks canonical mapping order, array order, missing-versus-null defaults, opaque config and mutation isolation.
- `app/workflow/topology.py:463` adds only a private default-off mode. Its actual round-component natural sources (`:521`) feed the existing `_round_facts`, `_join_regions` and `_guarantees` algorithms; it does not invent a node, edge, cross-component guarantee or alternate guarantee algorithm. The normal branch (`:528`) retains actual-entry activation. Real chain, disconnected/conditional/fan-out/cycle contrasts and inactive old split behavior appear at `test_snippet_prepare.py:500`, `:557`, `:573`, `:600`, with negative counterparts at `:377` and `:399`.
- `app/workflow/validation.py:1294` shares declaration-independent source-shape checks while retaining formal nonexistent-node lookup ordering (`:1435`). The current implementation does not infer source declarations/kind from metadata, reject formally tolerated config/secrets suffixes or free meta paths, or modify public signatures. Current tests at `test_snippet_prepare.py:693` and `:714` cover impossible originals and tolerated paths.
- `app/workflow/snippet.py:550` bounds necessary closure with `allow_pin=False`; `validation.py:2561` prepares selected/required immutable facts without pin upgrades. `test_snippet_prepare.py:250`, `:635`, and `:657` cover target-ID cycles, closure capacity, context isolation and child mapping types.
- `app/workflow/validation.py:2426` produces depth-bounded value-free metadata; newly copied node paths are excluded at `:2703`. The required/unused deep-declaration contrast is covered at `test_snippet_prepare.py:360`, `:435`, and `:681`.

### Issues

#### Critical (Must Fix)

- None found in the reviewed Task3 scope.

#### Important (Should Fix)

- **Q-I1 — Copied node's invalid Answer marker is downgraded to draft.** `app/workflow/validation.py:2601` sends every `_check_answer_outlets(candidate)` result to `draft`. The formal checker distinguishes missing root outlet from a node-local violation: a `future_plugin` (also a non-LLM/react built-in) carrying `is_answer=true` in a chat produces `ANSWER_OUTLET_INVALID` at `nodes/<index>/is_answer` (`validation.py:637`). A real prepare of that snippet nevertheless returns `ready_to_apply=true`, a patch, and no blockers. Setting a real entry afterwards leaves formal validation rejecting exactly that marker, so this is not a wiring or missing-root-output problem. Apply cause/scope classification: a marker violation on a copied node blocks; missing root Answer or an unrelated existing invalid marker remains draft. Add the direct marked/unmarked contrast and an unrelated-existing-marker contrast. The single focused offline probe below confirmed this against the frozen candidate.
- **Q-I2 — Rewritten path is not a unique identity for an original read.** `app/workflow/validation.py:2507`/`:2517` remove sites by `(location, original unresolved path)`, but the scanned candidate already contains redirected paths. `:2544` similarly builds a single-value `uses` dictionary keyed by `(location, redirected path)`; at `:2629` the later unresolved source can overwrite the filled one. Concrete input: template `${input.one}/${input.two}`, two actual dependencies, binding only `input.one → input.two`, and an empty target with no `input.two`. Both placeholders become the same extracted candidate ref; the missing original `input.two` hides the submitted invalid target. The result has only `SNIPPET_BINDING_MISSING` instead of also rejecting `REF_NOT_FOUND`. This violates the explicit same-location obligation and changes the eventual 422-versus-incomplete contract even though no patch is returned. Preserve original source/use provenance through rewriting, or independently validate each explicitly bound original use before suppressing unresolved reads. Do not solve this by letting unresolved sources inspect same-named target facts. The existing test at `tests/unit/workflow/test_snippet_prepare.py:331` uses a *different* target (`input.absent`), so it does not answer the equality case. Independently traced statically here; the controller reported that the SPEC seat already confirmed this exact case with its one offline probe, so this seat did not duplicate the probe.

#### Minor (Nice to Have)

- **Q-M1 — Existing warning output remains non-pristine.** `docs/changelog/workflow-reimp/evidence/p6-03/task-3/final-unit-02.log:198`–`:207` retains four `LangGraphDeprecatedSinceV10` warnings from `app/workflow/nodes/react_node.py:132` (`create_react_agent`). These are inherited, outside Task3 edits and not grounds to discard the passing regression evidence, but must remain explicit follow-up rather than be described as closed or warning-free.
- **Q-M2 — Test name overstates what it checks.** `tests/unit/workflow/test_snippet_prepare.py:323` says `...binding_provider_must_be_valid`, but only prepares a snippet with no binding against an unrelated malformed Python node. Rename to describe unrelated-node classification, or make a future necessary-*declaration* contrast explicit. An unrun provider's unrelated Python body is intentionally not an additional blocker: `validation.py:2297` scopes such providers to output declarations. The provisional concern about provider runtime configuration was withdrawn after this named check; no duplicate broad test was run.

### Evidence and named-risk checks

- Read the task-reviewer prompt, Task3 brief/global constraints/Task2 handoff/Task3 report in full; read frozen CONTRACT-v2 §4.3/§4.5/§4.18, target spec, and both controller boundaries. Reviewed the supplied package once in passes through private `/tmp` extracts, deduplicating byte-identical source snapshots and inspecting unique historical deltas/raw failures. No git commands, suite reruns, dependency installs, product/test edits, service starts, registry/Node execution, network/LLM/DB calls or subagents were used.
- Named risk **shared formal behavior**: inspected complete archived helper bodies where diff hunks stopped mid-function: `_round_facts`, `_join_regions`, `_guarantees`, `_RefScope`, `_check_visibility`, `_node_ref_sites`, `_prepare_subworkflows`, `_debug_components`, and `_snippet_needed_keys`. These were already in the supplied source snapshots, not a broad checkout crawl. This establishes why normal actual-entry behavior stays unchanged and why unrun providers require declarations rather than unrelated execution configuration.
- Named risk **component/metadata validity and nonmutation**: checked the supplied unchanged DSL/snippet-model/catalog snapshots, full runtime-site scanning/rewrite, candidate/local deep-copy preparation, scope-based field-depth checks, and current prepare/rewrite tests. No LLM/HTTP/React runtime config module import or cloned formal config model was added. Task4 admission remains necessary.
- Named risk **evidence/source identity**: independently hashed all 601 referenced snapshots across 24 completed command manifests, checked every `source_changed_during_command={}`, and matched current six product/test source hashes to all four final gates. Historical `coverage-final-01`/`final-unit-01` are not used as current acceptance. The integrity verifier's own log reports 23 prior completed commands because it was running during that check; the completed archive contains 24. Controller prior-evidence audit is provenance support, not semantic approval.
- Raw failures are retained and interpreted correctly: missing interfaces (RED import failures), two interim unused imports, same-site/target-component failures, needed-scope failures, deep metadata exception, and original-shape failures precede their corresponding fixes. `red-memory-rule-01.log:64` used nonexistent `window_size` and is **not valid product RED**; `red-memory-rule-02` uses actual `window=0` and exposes the real classification defect before its fix.
- Current recorded gates: `final-unit-02.log:207` **3834 passed / 442 deselected / 4 existing warnings**; `coverage-final-02.log:44` **738 passed**; `final-lint-02.log:2` all checks passed; `final-typecheck-02.log:2` **0 errors / 0 warnings / 0 informations**. They are existing runs for the exact frozen source, not rerun by this reviewer.
- Independent coverage recalculation used added/modified line numbers parsed from the supplied raw product diff, intersected with executed-or-missing statement lines in `coverage-final-02.json:1`. Result: snippet **182/182 (100%)**, topology **7/7 (100%)**, validation **211/229 (92.14%)**, resolver **21/21 (100%)**, total **421/439 (95.90%)**. All nonzero changed-file denominators exceed 80%. Uncovered validation lines: 1394, 1432, 2400, 2410, 2411, 2416, 2419, 2474, 2534, 2625, 2626, 2665–2668, 2678, 2679, 2686. Coverage satisfies the quantitative threshold but does not disprove Q-I1/Q-I2.

### Focused offline probe: Q-I1

- Named doubt not answered by existing runs: can a newly copied node's invalid Answer marker be misclassified as a missing/unconnected root outlet?
- Exact argv: `['/bin/bash', '-c', 'source /private/tmp/p6-03-env.sh; P6_ALLOW_PG=0 uv run python /private/tmp/p603-quality/answer-probe.py']`.
- Cwd: `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent`; exit **0**; before/after source hashes identical. The probe compares two real pure prepare calls and formal validation with an actual entry; it does not execute nodes. It asserts target/snippet nonmutation.
- Probe source (retained verbatim here so `/tmp` is not the only durable evidence):

```python
from copy import deepcopy
from rich import print
from app.workflow.dsl import WorkflowDefinition
from app.workflow.snippet import _prepare_snippet
from app.workflow.snippet_models import SnippetLimits
from app.workflow.validation import ValidationContext, validate_definition
base={"workflow_id":"target","entry_point":"","nodes":[],"edges":[],"kind":"chat"}
snippet={"format":"workflow-snippet","snippet_version":1,"schema_version":"2","source":{"workflow_id":"source","kind":"chat"},"nodes":[{"key":"copy","type":"future_plugin","is_answer":True}],"edges":[],"layout":{},"dependencies":[]}
before=deepcopy((base,snippet))
for marker in (False,True):
    snippet["nodes"][0]["is_answer"]=marker
    result=_prepare_snippet(base,snippet=snippet,bindings=(),ctx=ValidationContext(),limits=SnippetLimits())
    candidate=WorkflowDefinition.model_validate({**base,"entry_point":"copy","nodes":snippet["nodes"]})
    print({"is_answer":marker,"ready":result.ready_to_apply,"blockers":[(i.code,i.path) for i in result.report.issues],"draft":[(i.code,i.path) for i in result.draft_report.issues],"formal":[(i.code,i.path) for i in validate_definition(candidate,ValidationContext()).issues]})
assert (base,snippet)==before
```

- Before-source inventory (also equals after-source inventory):

```json
{
  "app/workflow/snippet.py": "d307a5f52e33f7c225fae016e60a8187d94457312223d0cec472cce22ebc1a66",
  "app/workflow/validation.py": "b12dc711a5d55343dc1a669d7b2eed9ebf88f607e5104b59f3ce17c2a2fb3b6f",
  "app/workflow/topology.py": "de48a8b95bbb062b6406386377f206df8cef23799d97e42ad38813dc1ad9d10e",
  "app/workflow/value_resolver.py": "862f431318e5fe9c2bbecf4ffd00ac1619b9c7254fa794cf3ff90398bcf12606",
  "app/workflow/dsl.py": "e0541e4d8fa919c8da038e9750c2d9c1fe1db87814e0b8e82107aafbd2e7c2ee",
  "app/workflow/snippet_models.py": "c81ed3e3173c6fd54dfa5427e5b97b00e7f5f119433b590ac7ffc19b9b0203c0",
  "/private/tmp/p603-quality/answer-probe.py": "e7e97a1962e0b9b6f0653ef11b84c33cc6544f52d4aebb0aeea7c141d10e975a",
  "/private/tmp/p6-03-env.sh": "3da487d688362a505197a8e98da103cbf8e369627eb06f428fa8b514fde43b14"
}
```

- Raw merged output, unmodified:

```text
{
    'is_answer': False,
    'ready': True,
    'blockers': [],
    'draft': [
        ('ENTRY_MISSING', ('entry_point',)),
        ('ANSWER_OUTLET_MISSING', ('outputs',))
    ],
    'formal': [('ANSWER_OUTLET_MISSING', ('outputs',))]
}
{
    'is_answer': True,
    'ready': True,
    'blockers': [],
    'draft': [
        ('ENTRY_MISSING', ('entry_point',)),
        ('ANSWER_OUTLET_INVALID', ('nodes', '0', 'is_answer'))
    ],
    'formal': [('ANSWER_OUTLET_INVALID', ('nodes', '0', 'is_answer'))]
}
```

### Assessment

**Task quality: Needs fixes.**

**Reasoning:** The one-pass rewrite, real component proof, isolation and quantitative verification are strong, but original-read identity can collapse and a copied node-local contract violation is incorrectly drafted. Close Q-I1/Q-I2 with scoped RED/GREEN evidence and independent limited re-review before Task3 commit or downstream delivery.
