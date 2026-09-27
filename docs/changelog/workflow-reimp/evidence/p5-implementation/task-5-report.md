# Task 5 implementation report

## Scope

Implemented `check_publish_gate(defn, ctx)` without changing its signature, the validation context, or existing topology interfaces. Changed only the planned production modules and the new focused test file.

- Resolve parent pins/child output contracts through the existing isolated P4 normalization and selected-version facts; never query a database or mutate the supplied definition/context.
- Build V-23 unique terminal producer obligations for every declared required task/chat output. Optional producer fields do not prove required flow fields.
- Prove chat Answer separately, honoring declared `outputs.answer` precedence. Different mutually exclusive marked Answer nodes can collectively satisfy the same outlet obligation. Extra required chat fields (including `citation`) remain mandatory.
- Add one reusable pure topology proof over the existing analyzed outer graph: conditional successors intersect producer-group guarantees; activated unconditional fan-out unions them, including distinct terminal contributions at END. Invalid topology and unreachable declarations cannot manufacture guarantees. Loop body nodes receive no credit because a zero-round completion is possible.
- Use a least fixed point for cycles, seeded with no recursive-successor assumptions. Guaranteed entry-node Answers can pass; skipped earlier-round producers and unproven recursive exits fail conservatively.
- Check the complete selected dependency chain for published snapshot status, not current metadata status. Missing/inconsistent facts fail closed. Nested failures identify the root dependency DSL locator plus the actual nested selected ID/version.
- Emit publish-phase `PUBLISH_OUTPUTS_INCOMPLETE`, `ANSWER_OUTLET_MISSING`, and `PUBLISH_DEP_NOT_PUBLISHED` issues with deterministic field/node locators and Chinese rule messages. Existing aggregate 422 projection remains unchanged.

## TDD evidence

All commands used the supplied offline environment:

```text
APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1
UV_CACHE_DIR=/private/tmp/p5-uv-cache
TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache
```

RED: `uv run pytest -m unit tests/unit/workflow/test_publish_gate.py -q`

Result: **14 failed, 2 passed in 1.16s**. The placeholder returned no issues for conditional missing outputs, a skipped Answer arm, missing citation, incomplete parallel/loop/cycle paths, unreachable/optional producers, draft selected pins, and a nested draft pin. Assertions failed on absent publish issues, not infrastructure errors. Log: `/private/tmp/p5-t5-red.log`.

Initial GREEN: same command, **16 passed in 0.74s**. Log: `/private/tmp/p5-t5-green.log`.

Additional self-review regressions cover conservative cycle exit handling, explicit END fan-out, reordered node declarations, malformed/missing dependency facts, invalid topology, and an always-produced explicit answer with a missing citation.

Focused coverage run: `uv run pytest -m unit tests/unit/workflow/test_publish_gate.py --cov=app.workflow.topology --cov=app.workflow.validation --cov-report=json:/private/tmp/p5-t5-coverage.json -q`

Result before the final explicit-answer/citation regression: **22 passed in 1.48s**. New-function statement coverage: `guaranteed_completion_groups` **21/21**, `check_publish_gate` **24/24**, `_publish_dependency_issues` **17/17** (100%). Log: `/private/tmp/p5-t5-focused.log`.

## Project gates

Initial full unit run: `uv run pytest -m unit` → **2941 passed, 379 deselected in 58.18s**. Initial `make lint` and `make typecheck` passed.

Final expanded-suite gates:

- `uv run pytest -m unit` → **2948 passed, 379 deselected in 58.67s**, including all 23 publish-gate cases. Log: `/private/tmp/p5-t5-unit-final.log`.
- `make lint` → **All checks passed**. Log: `/private/tmp/p5-t5-lint-final.log`.
- `make typecheck` → **0 errors, 0 warnings, 0 informations**. Log: `/private/tmp/p5-t5-typecheck-final.log`.
- `git diff --check` → clean.

Final unit output contains no warnings or failures.

## Files

- `app/workflow/topology.py`: reusable completion proof; existing analyzer unchanged.
- `app/workflow/validation.py`: publish gate and selected dependency status check.
- `tests/unit/workflow/test_publish_gate.py`: 23 pure unit cases.
- This local task report (not part of the implementation commit).

## Self-review and limits

Read the complete production diff and focused tests; confirmed frozen signatures, deterministic diagnostics, no infrastructure imports, no definition/context mutation, and no real network/LLM calls. `git diff --check` is clean. The published old-pin regression deliberately sets the latest/current definition to draft; the inverse test ensures a current published definition cannot bless an older draft pin.

The completion proof intentionally does not solve termination or infer predicate truth. A cycle whose output exists only after a recursive exit can be conservatively rejected even if every finite successful execution would eventually produce it; the regression explicitly records this limit. All loop bodies are conservatively treated as possibly absent, including configurations that might be provably nonempty with a more sophisticated analysis. Both limits obey the approved reject-when-unproven requirement; runtime output/Answer verification remains required.

No implementation-scope conflict, worktree, push, merge, deployment, or subagent was introduced. No store/API/App work is included; those remain subsequent task scope.

## Commit

`ed6adb7 feat(workflow): gate publish on guaranteed outputs` — only the three planned implementation/test files; working tree clean after commit. Local Git metadata required a sandbox escalation, which was approved. No hook failures.

## Independent-review fixes (2026-09-27)

Both blocking findings in `task-5-review.md` were confirmed and corrected. This section supersedes the initial report's cycle-exit limitation: a provider on every successful exit is now proven without requiring termination.

### Changes

- Reuse the frozen `evaluate_condition_static` evaluator on ordered outgoing routes. Statically false routes are skipped; the first statically true route ends routing consideration. Earlier unknown routes remain feasible alternatives. A router with no feasible match is not converted into an implicit END; only a node with no declared outgoing edges is an implicit successful terminal.
- Compute possible finite successful completion as a least fixed point (conditional OR / activated fan-out AND). Then compute producer guarantees as the greatest fixed point restricted to successful successors (conditional intersection / activated fan-out union). A mandatory successful cycle exit therefore constrains every finite successful run, while early output-free exits remain counterexamples. Closed recursive arms cannot manufacture vacuous guarantees; every active parallel arm must admit completion.
- Correct conditional fixtures to compare distinct `input.query` values, with proper task input declarations and chat's reserved query, so alternative paths described by the tests can actually be selected under first-match routing.
- Add coverage for true-first and false-first route pruning, unknown-before-true fallback, mandatory cycle exits, early END, nonterminating cycle alternatives, a nonterminating activated parallel arm, and distinct Answer-producing cycle exits.
- Only `app/workflow/topology.py` and `tests/unit/workflow/test_publish_gate.py` changed in this follow-up. No frozen signature or validation-context change.

### RED / GREEN and checks

Same offline environment as above.

- RED: `uv run pytest -m unit tests/unit/workflow/test_publish_gate.py -q` → **4 failed, 24 passed in 1.09s**. Failures reproduced mandatory-exit cycle rejection, both ordered-literal pruning cases, and incorrect acceptance of an all-false router. Log: `/private/tmp/p5-t5-fix-red.log`.
- Initial GREEN: same command → **28 passed in 0.77s**. Log: `/private/tmp/p5-t5-fix-green.log`.
- Expanded GREEN with soundness regressions: `uv run pytest -m unit tests/unit/workflow/test_publish_gate.py --cov=app.workflow.topology --cov-report=json:/private/tmp/p5-t5-fix-coverage.json -q` → **31 passed in 1.34s**. Log: `/private/tmp/p5-t5-fix-focused.log`.
- Full unit before final style/type cleanup: `uv run pytest -m unit` → **2956 passed, 379 deselected in 58.78s**. Log: `/private/tmp/p5-t5-fix-unit.log`.
- Initial lint/typecheck identified a production `assert` prohibited by S101 and reuse of one local name for different types. Replaced the assert with a fail-closed facts/DSL consistency guard and separated the local names. Re-runs: `make lint` → **All checks passed**; `make typecheck` → **0 errors, 0 warnings, 0 informations**. Logs: `/private/tmp/p5-t5-fix-lint.log`, `/private/tmp/p5-t5-fix-typecheck.log`.

### Self-review

Confirmed literal route evaluation uses the existing frozen evaluator, avoids input/context mutation, and only removes routes proven impossible by ordered static evaluation. Unknown predicates remain an overapproximation, so predicate correlations cannot cause a false acceptance. For each output/Answer group, the guarantee equations are the complement of the existence of a finite successful completion avoiding that group's producers; this supplies the successful-path cycle proof without a termination assumption. Tested AND/OR distinctions and direct-END counterexamples. Existing V-23 provider selection and selected-snapshot publication checks remain unchanged.

Remaining conservatism: no arbitrary predicate-implication solving and no credit for loop body execution on potentially zero-round paths. The previously documented rejection of mandatory successful cycle exits has been removed.

Final-source verification after cleanup:

- Focused coverage: **31 passed in 1.32s**, `guaranteed_completion_groups` **50/51 executable statements covered (98%)**; only the defensive mismatched-facts guard is uncovered. Log: `/private/tmp/p5-t5-fix-focused-final.log`; coverage: `/private/tmp/p5-t5-fix-coverage-final.json`.
- `uv run pytest -m unit` → **2956 passed, 379 deselected in 55.80s**. Log: `/private/tmp/p5-t5-fix-unit-final.log`.
- Final `make lint`, `make typecheck`, and `git diff --check` are clean. No warnings or failures remain.

Review-fix commit: `f78481f fix(workflow): prove outputs across successful cycle exits`. Only the two follow-up files were committed; working tree is clean.
