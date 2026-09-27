### Spec Compliance

- ❌ Issues found: the conservative proof rejects graphs with readily available static proofs, contrary to the review requirement that false rejection be limited to genuinely unavailable proof. Conditional edge ordering is ignored (`app/workflow/topology.py:558`), and the least-fixed-point cycle proof rejects a unique mandatory successful exit (`app/workflow/topology.py:551`).
- ⚠️ Cannot verify from this task diff: compiler enforcement of activated fan-out barriers and runtime output projection remains unchanged. These are existing §4.9/V-23 prerequisites, not additional findings against this task.

### Strengths

- `app/workflow/validation.py:451`: required fields are tied to unique terminal providers; optional provider fields cannot establish required workflow fields, and declared answer precedence is kept separate from extra required chat outputs.
- `app/workflow/validation.py:515`: dependency traversal checks selected immutable snapshots recursively and retains the root dependency locator; `tests/unit/workflow/test_publish_gate.py:211` exercises inverse current-versus-selected publication status and input immutability.
- `tests/unit/workflow/test_publish_gate.py:263`: explicit END fan-out and declaration-order independence have direct pure-unit regressions; production code introduces no database access.

### Issues

#### Important (Should Fix)

1. **[P1] First-match conditional semantics are discarded, rejecting statically proven publications.** `app/workflow/topology.py:558` collects every declared successor and intersects them without honoring edge order or static condition evaluation. A graph with first edge `truthy(True)` to terminal `emit(value)` and a later edge to `skip` is rejected, although §4.9 makes the first edge unconditional in effect and §4.4 supplies literal static evaluation. This is not unavailable proof. Prune provably impossible ordered alternatives before calculating guarantees, while retaining conservative treatment for genuinely unknown predicates. The new helper at `tests/unit/workflow/test_publish_gate.py:28` also puts the identical predicate on both conditional alternatives: under first-match semantics the second branch is unreachable. Consequently several tests described as testing mutually exclusive executable paths actually encode impossible alternatives; use distinct/complementary predicates or a final literal-true fallback, and add a positive ordered-constant regression.

2. **[P1] Mandatory successful cycle exits are rejected without needing any termination proof.** `app/workflow/topology.py:551` seeds recursive guarantees empty and computes the least fixed point. For `dispatch -> again -> dispatch` or `dispatch -> emit(value) -> END`, every successful completion necessarily executes the unique terminal provider, irrespective of whether some other executions diverge or hit the finite runtime budget. That is a finite graph proof over successful exits; proving termination is unnecessary. The implementation's stated limitation and `tests/unit/workflow/test_publish_gate.py:252` instead codify rejection of this case. Analyze reachable successful exits/SCC boundaries (or an equivalent sound successful-path proof), accepting this graph while continuing to reject a cycle that can exit before its provider. Correct the regression's duplicate predicates as above so both recurrence and exit are feasible.

#### Minor (Nice to Have)

- None.

### Assessment

**Task quality:** Needs fixes.

**Reasoning:** The field obligations and selected-version dependency checks are well scoped, and no false acceptance was established. However, two concrete classes with available static proof are rejected, and conditional test fixtures do not model the runtime routes their descriptions claim.

### Checks

- Read the supplied `f3b0d41..ed6adb7` diff once; reviewed CONTRACT-v2 §4.4/§4.9/V-23 and Spec-P5 §3/TC-P5-05.
- One focused outside-diff check: risk that selected pins could silently use current metadata or mismatched snapshot identities. Inspected unchanged `_selected_child` and `_prepare_subworkflows` at `app/workflow/validation.py:303` and `:318`; identity/version matching and deep-copy normalization are present. The adjacent existing nesting checker rejects repeated workflow IDs, so dependency-cycle validation is already supplied by the aggregate chain.
- One focused executable check, no broad retest: invoked the gate on (1) literal-true first conditional edge with a later skipped alternative and (2) a dispatch cycle with a sole value-producing exit and literal-true fallback. Both returned `PUBLISH_OUTPUTS_INCOMPLETE` at `outputs/0`, confirming the two over-rejections. Exit code 0; no warnings. No code, index, HEAD, or branch mutation; only this requested review artifact was written.

## Scoped re-review — ed6adb7..f78481f

### Spec Compliance

- ✅ Spec compliant for both previously blocking findings. `app/workflow/topology.py:530` now applies the frozen static evaluator in declaration order, skips false edges, stops after the first true edge, retains unknown predecessors, and distinguishes an all-false router from an implicit terminal.
- ✅ `app/workflow/topology.py:530` separates possible finite completion (least fixed point, conditional OR / activated fan-out AND) from universal producer guarantees (greatest fixed point, conditional intersection / fan-out union). Mandatory successful cycle exits are accepted; an early output-free END removes the guarantee; an activated nonterminating arm prevents the parent from acquiring a completion proof.

### Strengths

- `tests/unit/workflow/test_publish_gate.py:28`: conditional fixtures now use distinct input values, so first-match routing can select the advertised alternatives. Task fixtures declare the input explicitly.
- `tests/unit/workflow/test_publish_gate.py:319`: added regressions cover literal ordering, unknown-before-true fallback, early END, all-false routing, closed recursive alternatives, nonterminating activated fan-out, and alternative Answer exits. The mandatory-exit regression at `:252` now asserts acceptance.
- `app/workflow/topology.py:530`: the fixed-point direction is sound for the modeled successful executions. For each group, missing a guarantee is equivalent to the existence of a finite successful producer-avoiding execution: conditional avoidance uses OR, and avoiding across every activated arm uses AND. Complementing that least-fixed-point property gives the implemented greatest-fixed-point guarantee calculation. Restricting successors to the independently computed completion set prevents closed cycles from supplying vacuous evidence.

### Issues

- No remaining blocking or minor findings in this scoped fix. Both original P1 findings are resolved. Unknown predicate correlations remain a conservative overapproximation; neither changed pruning nor fixed-point initialization establishes a false acceptance in the reviewed cases.

### Assessment

**Task quality:** Approved.

**Reasoning:** The fixes address the underlying routing and cycle semantics, with positive and negative regressions that exercise genuine selectable alternatives. Frozen interfaces, provider obligations, and selected-snapshot dependency checks are unchanged.

### Checks

- Read the supplied `ed6adb7..f78481f` diff once and the updated implementation report, including its final-source focused/full-unit/lint/typecheck evidence. No broad rerun or additional outside-diff check was needed; the prior named doubts are answered directly by the changed implementation and regressions.
- No production/test code, index, HEAD, or branch mutation; appended only this requested review artifact.
