- **I1 — A stopped task prevents the next task from being displayed. — ADDRESSED.** `agent-web/src/composables/useChatStream.ts:411–430` captures the prior task, stops/increments its generation, removes any unconfirmed Answer and clears its active task/cursor before starting the new round. `:358–360` can therefore bind t2 independently. The new stop → t2 final regression checks the resulting single final Answer and absence of t1 polling.
- **I2 — Stop/session guards do not invalidate in-flight asynchronous work. — ADDRESSED.** `agent-web/src/composables/useChatStream.ts:497–502` monotonically invalidates requests on stop; session switching calls it at `:582–584`, and new rounds call it at `:414` and capture another generation at `:430`. SSE callbacks/errors check generation at `:454,462`; the finalizer also checks its own captured controller at `:474–475`. Poll success/error and nested history recovery check generation at `:388,403,248,254`; `:378–385,405–406` serialize polls. History/status continuations check generation at `:509,525,552,562`, and the watcher error handler is guarded at `:598`. Added tests cover replacement, stop rejection, A→B→A history/poll settlement, old SSE finalization and nonoverlapping polls. These guards address the reviewed stale-operation paths.
- **I3 — Child-run frames corrupt the audit address. — ADDRESSED.** `agent-web/src/composables/useChatStream.ts:296–303` binds workflow/run identity from task initialization or a root frame (`run_id === root_run_id`); a child cannot overwrite the root workflow. In the frozen frame contract, root run frames contain the workflow ID. Added reducer and view tests cover root → child → incomplete and the actual `getWorkflowRun('root-workflow', 'root')` call. Task-status/update `run_id` remains the task's root identity, not a child-frame workflow/run mix.
- **I4 — Expired replay hides authoritative final history behind a stale provisional snapshot. — NOT ADDRESSED completely.** The original immediate expiration/incomplete-status path is corrected at `agent-web/src/composables/useChatStream.ts:554–565`: it restores the already-authorized projection. Pending → incomplete recovery with a successful fresh history read is also corrected at `:245–261`. However, the newly claimed fallback is not an independent authoritative snapshot: `:511–512` assigns the same array to `authorizedHistoryItems` and `items.value`, and live `:441`/`:275` pushes mutate it. If recovery's history read fails, `:255` restores that contaminated array, bypassing the `else if (!finalAnswer)` removal branch. A normal load → live partial → incomplete poll → failed history refresh leaves the unconfirmed partial in the settled recovery display. Read-only probe A reproduced this with real Vue reactivity and actual transpiled composable/cursor source. Preserve an independent authorized projection and test the rejected-refresh branch; do not treat the current mutable live array as last successful history.

### New Breakage in the Fix Diff

- **Important — New history fallback can erase an already received final Answer.** `agent-web/src/composables/useChatStream.ts:255` unconditionally assigns the last successful history when the fresh read fails, even when replay has just delivered `answer_final` and `finalAnswer` is true. Reproduction: restore a saved partial snapshot after reading an older empty authorized history; task status is pending; the next contiguous poll contains `answer_final='known final'` but reports replay incomplete (for example, final was cached but subsequent completion was not); the fresh history request fails. `:389–390` first correctly applies the final, then `:394` enters recovery, and `:255` replaces it with `[]`. Probe B returned `items: []` with the correct audit offer. Before this fix, that poll's recovery path retained the received final. Preserve independently confirmed final content when fallback history predates it, or reconcile history and final delivery explicitly. Add this case alongside the alias regression. This is part of the same I4 fallback correction, not a request for new product semantics.

### Out-of-Scope Observations

- None.

### Checks and Evidence

- Read the supplied `review-58ee96f..6941d39.diff` once; checked only its changes, directly relevant reducer/view context, and frozen `CONTRACT-v2.md` §4.16 / `spec-p6-01b-sse.md` §2.2/§2.5. No git operations, product edits, suite reruns, network calls or delegated reviews.
- Confirmed supplied log footers: `task-6-fix1-focused-final.log` has 53 tests / 4 files and names workflow chat, legacy chat, message-list and session-view tests; `task-6-fix1-frontend-full-final.log` has 876 tests / 88 files. Frontend type/build exit 0; backend log has 3151 passed / 409 deselected; Ruff clean; Pyright 0 diagnostics. These are inspected existing evidence, not reviewer reruns. Existing warning categories remain as disclosed.
- Ran two focused read-only probes because no submitted test exercises recovery history rejection with a mutable fallback or a newly delivered final. Both load the actual source using `typescript.transpileModule` (CommonJS, ES2022) into a Node VM, inject installed real Vue, the actual compiled cursor helper, mocked chat/SSE/auth APIs, a Map-backed sessionStorage and a captured timer callback. No checkout files were created for these probes. An initial harness attempt lacked VM `AbortController` and failed before exercising recovery; it was corrected, and the two results below are from successful runs.

**Probe A scenario source** (with the harness above):

```js
// fetchMessages initially resolves one historical assistant row.
// sseFetch emits task_init(seq=0,w1/r1), then answer_delta(seq=1).
// fetchTaskUpdates resolves events:[], replay_state:'incomplete'.
const chat = useChatStream(vue.ref('s1'));
await chat.loadHistory();
await chat.send('new question');
historyFails = true; // subsequent fetchMessages rejects Error('offline')
await tick();       // captured actual poll interval callback
// Read actual reactive items/recovery/streaming, then chat.stop().
```

Actual output:

```json
{"assistantMessages":["previous authoritative answer","unconfirmed partial"],"recovery":{"workflowId":"w1","runId":"r1"},"streaming":false}
```

**Probe B fixture and scenario source** (same source-loading harness):

```js
store.set('chat:task:s1', JSON.stringify({
  taskId:'t1', cursor:1,
  items:[{kind:'message',role:'user',content:'q'},
         {kind:'message',role:'assistant',content:'partial'}],
  workflowId:'w1', runId:'r1', workflowAnswer:true,
  finalAnswer:false, ownerId:null, roundStartIndex:0
}));
// Initial fetchMessages => {messages:[],pending_interrupt:null}.
// fetchTaskStatus => {status:'running',replay_state:'pending'}.
// fetchTaskUpdates => {
//   events:[{type:'answer_final',task_id:'t1',seq:2,content:'known final'}],
//   status:'done',replay_state:'incomplete',replay_incomplete:true,run_id:'r1'
// }.
const chat = useChatStream(vue.ref('s1'));
await chat.loadHistory();
fail = true; // subsequent fetchMessages rejects Error('offline')
await tick();
// Read actual reactive items/recovery, then chat.stop().
```

Actual output:

```json
{"items":[],"recovery":{"workflowId":"w1","runId":"r1"}}
```

### Verdict

**Fix round: Findings remain open — I4.** I1–I3 are addressed. I4's primary refresh path is fixed, but the failed-history fallback remains unsafe and introduces loss of a newly confirmed final Answer. Correct and test those two fallback cases before accepting Task 6.
