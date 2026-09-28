# Task 7 independent-review P2 follow-up

Base: `1380054`. The review found that `watch(() => [workflow_id, kind])` returns a new array whenever the parent replaces `definition`, even when both identity values are unchanged. Authority GET after publication consequently cleared publication/no_change messages and open history; chat description edits refetched Apps.

Fix: use Vue multi-source watch with independent workflow_id and kind getters. No backend or runtime semantic changes. Only true identity changes invoke the reset/fetch callback.

RED: `red.log` shows three new integration failures against the previous source: publication and no_change notices disappear after the real designer authority reload, and two chat description edits cause three total App requests instead of one. Tests mount the real designer and management child, mocking only APIs/canvas/library UI boundaries.

GREEN: `focused.log`: 21 tests passed. The new tests also verify open version history survives publication plus authority definition replacement; actual workflow ID change resets history and refreshes chat Apps; chat→task resets the chat section without fetching; task→chat fetches again.

Final gates: `vitest-full.log`: 843 passed in 83 files; `typecheck.log`: vue-tsc passed; `build.log`: production build passed (existing bundle advisory remains); committed diff check passes. Captured logs have trailing whitespace normalized; results are unchanged. Backend files unchanged and backend gates from initial Task 7 remain applicable. Independent scoped re-review pending.
