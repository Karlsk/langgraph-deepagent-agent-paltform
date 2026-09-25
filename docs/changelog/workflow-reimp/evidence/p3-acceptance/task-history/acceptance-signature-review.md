# P3 acceptance signature fix: scoped independent review

**Verdict: ADDRESSED. New breakage in the two-file fix: none found.** This verdict covers only the frozen `WorkflowRegistry.register_workflow` interface finding at base `176a48d` and the fix at HEAD `963faa4`. Refreshed formal acceptance is a separate verification step.

## Contract and code

The active `docs/changelog/workflow-reimp/CONTRACT-v2.md` explicitly supersedes the v1 contract for this scope. Its §4.11 freezes `register_workflow(self, defn: WorkflowDefinition, *, default_edges: dict[str, str] | None = None) -> str`. The implementation now has that exact parameter name, unqualified annotation, keyword-only `default_edges` and return annotation. No alias, extra parameter, or other public widening was added. The old v1 `definition` spelling is historical and does not govern P3.

The commit changes only `app/workflow/registry.py` and `tests/unit/workflow/test_registry.py`; `git diff --check 176a48d..963faa4` passes. Inspection of the method shows the prior deep copy, build-before-publication, lock, default-edge copy/reuse, definition and compile-cache updates, and returned workflow ID remain in the same order. Only the parameter/local references and type import changed. A source search found no Python `register_workflow(definition=...)` call to break. Existing focused tests cover default-edge replacement and failed eager replacement atomicity; their focused module passed.

The added test invokes `register_workflow(defn=defn)` with a valid definition, checks its stored value, then executes the workflow and asserts the expected output. It exercises the exact binding defect and a usable registration. Its retained RED log fails with `TypeError: ... unexpected keyword argument 'defn'`; the later focused GREEN log passes 39 tests.

## Retained verification evidence

The command metadata records actual process exits, and the corresponding logs show the outcomes:

| Check | Exit | Observed result |
| --- | ---: | --- |
| New keyword test before implementation | 1 | Expected `defn` binding failure |
| Focused registry module after implementation | 0 | 39 passed |
| Full unit suite | 0 | 2,716 passed, 328 deselected |
| Final repository lint | 0 | All checks passed |
| Typecheck | 0 | 0 errors, 0 warnings |
| Frozen-signature helper | 0 | 26 matches, no errors, including `WorkflowRegistry.register_workflow` |
| Changed-file lint | 0 | All checks passed |

The earlier repository lint exited 2 on an untracked acceptance evidence script (`final-machine-gates.py`), outside the two changed product files. After the controller archived that script as `.py.txt`, the retained final repository lint exited 0. The failed log is preserved, so this history is visible rather than silently treated as a clean first pass.

The command records identify pre-commit HEAD `176a48d` because checks ran against the edited working tree before commit. The final commit contains the same reviewed two-file diff. This scoped review did not rerun the broad suite or alter source, tests, or Git state.
