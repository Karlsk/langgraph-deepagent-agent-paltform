# P6-01A route-state re-review fix

Independent re-review of `f3c9fee` found that an accepted A→new route transition replaced the document while keeping `WorkflowMetaPanelV2` mounted. Invalid Config/State JSON text from A remained visible in the new document after the parent save guard reset.

Two actual memory-router component regressions now cover invalid Config and State drafts. Each confirms cancellation preserves A's text, then acceptance removes it from the new document. Before the component-key fix, the focused run failed both new cases (`2 failed, 3 passed`): the expected `{}` still displayed `{invalid A}`. Removing only the fix reproduced the same RED result in [route-meta-red.log](route-meta-red.log). The same tests pass with the fix in [route-meta-green.log](route-meta-green.log) (`5 passed`).

The meta panel now has a route-identity key: a new-document identity while creating, and a stable saved-workflow identity otherwise. This remounts its Config/State, FieldDef, and secret draft state when A changes to a blank new document without resetting local edits while typing a new workflow ID. The existing A→B load path clears the definition and unmounts the panel before B arrives.

Final frontend checks on the corrected tree: [full Vitest](full-vitest.log) `87 files, 853 passed`; `npm run type-check --prefix agent-web` passed; [production build](build.log) passed. No browser keyboard walk-through was run; the six palette actions use native HTML buttons as recorded in the first frontend review-fix evidence.
