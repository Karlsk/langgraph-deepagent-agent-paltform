# Acceptance signature fix report

- Scope: frozen public `WorkflowRegistry.register_workflow` signature in CONTRACT-v2 §4.11.
- Base: `176a48ddf54b35f301bba21aeddc650d4a4f116c`.
- Commit: `963faa4bc6fac46ba22ceaff8e71b3f34dd8611a` (`fix(workflow): align registry registration keyword with contract`).
- Changed only `app/workflow/registry.py` and `tests/unit/workflow/test_registry.py` in the commit. Controller acceptance files were left untouched.

The public method now spells its parameter `defn: WorkflowDefinition` exactly as CONTRACT-v2 §4.11. Its default-edges keyword, return value, deep-copy behavior, eager build, cache update, and atomic failed-replacement behavior are unchanged. No alias or expanded signature was added. A repository search found no `register_workflow(definition=...)` callers to update.

The new behavioral regression registers a valid definition with `register_workflow(defn=defn)`, confirms storage, and executes the graph to its expected output. Before implementation, that test failed with `TypeError: ... unexpected keyword argument 'defn'` (actual exit 1, `acceptance-signature-red.log`). After implementation, the focused registry module passed 39 tests (actual exit 0, `acceptance-signature-green-focused.log`). Existing default-edge and atomic replacement tests in that module also passed.

Required checks, using `test-env.sh` and `capture-command.py`, all passed on the changed source snapshot (the capture records name pre-commit HEAD; the commit contains those same source/test changes):

| Gate | Actual result | Log |
| --- | --- | --- |
| Full unit | exit 0; 2,716 passed, 328 deselected | `acceptance-signature-full-unit.log` |
| Repository lint | exit 0; all checks passed | `acceptance-signature-lint-final.log` |
| Typecheck | exit 0; 0 errors/warnings | `acceptance-signature-typecheck.log` |
| Frozen signature helper | exit 0; 26 checks, 0 errors; existing private adapter unchanged | `acceptance-signature-signatures.log` and `.json` |
| Changed-file lint | exit 0 | `acceptance-signature-scoped-lint.log` |

An earlier full-lint invocation exited 2 solely because a controller-generated, untracked `final-machine-gates.py` in the acceptance evidence directory was then in Ruff's input set. The controller archived it as `.py.txt`; full lint was rerun and passed. The failed invocation remains at `acceptance-signature-lint.log` for provenance. No PostgreSQL or external network was needed for this interface correction.

`git diff --cached --check` passed before commit. After commit, `git status --short` lists only the controller-owned untracked acceptance docs/evidence. Fresh scoped review and formal verification at the new HEAD remain controller-owned.
