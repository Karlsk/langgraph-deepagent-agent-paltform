# P6-01A frontend review fixes

Scope: route reuse in `WorkflowDesignerView`, stale workflow GET responses, and six `NodePalette` add actions. No backend behavior or contract changed.

The initial regression run failed as expected: A→B retained A, A→new retained A, a late A GET replaced B, and palette items were non-semantic draggable `div` elements. See [RED log](p6-01a-frontend-red.log).

The editor now guards unsaved drafts on both route leave and same-component route updates, resets local drafts on accepted workflow identity changes, clears the old document before route loads, and ignores late GET results. Same-ID authority reload after publish preserves the open actions panel. The palette uses native disabled-aware buttons, so Enter/Space keyboard activation and click use the same add action; the unused drag affordance is removed.

| Check | Result | Evidence |
| --- | --- | --- |
| Focused Vitest | 5 files, 72 tests passed | [log](p6-01a-frontend-focused.log) |
| Full Vitest | 87 files, 851 tests passed | [log](p6-01a-frontend-full-vitest.log) |
| `npm run type-check` | passed | [log](p6-01a-frontend-typecheck.log) |
| `npm run build` | passed | [log](p6-01a-frontend-build.log) |

The full suite emits existing Happy DOM `--localstorage-file` and `router-view` warnings; Vite reports the existing large bundle warning. None failed the checks. Keyboard activation relies on native button behavior; the tests verify button semantics, disabled behavior, mouse add behavior, and real Vue Router reuse, while an automated browser keyboard walk-through was not run.
