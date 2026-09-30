# Task 3 fix-round-1 scoped re-review

Base: `9d1b087b9ebc35ddebafdc5e477f82f55c940c0d`. Head: `7a7391fd4a837ec5265718eda1e5a3729a22d958`.

Overall verdict: **APPROVED for this fix round. Original Important finding ADDRESSED. No new Critical or Important finding in the fix.**

Scope: read Task 3 brief, original review, implementation/fix report, supplied fix diff once, controller ruling in progress.md, and governing CONTRACT-v2 §4.16 / spec-p6-01b-sse §2.2–2.3. Targeted surrounding source inspection was limited to the changed finalization path, allocation, metadata marking, shared read proof, and live close/order behavior. No production code, index, branch, or HEAD changed. This report is the only write.

## Original Important finding: ADDRESSED

- `app/services/agents/task_buffer.py:267–273` no longer changes the submitted ordinary frame after acknowledgment failure. Allocation still precedes serialization; the sticky producer fault prevents later event appends and marks subsequently allocated frames instead.
- `app/services/agents/task_buffer.py:300–306` likewise preserves the serialized done and records final acknowledgment uncertainty privately. No retry, cached-frame patch, or second terminal allocation was introduced.
- `app/services/agents/stream_bridge.py:139–148` suppresses live delivery of that uncertain terminal, closes the transport, marks the bridge finished, and stops its worker/heartbeat. The existing finish lock/idempotence still prevents a second done.
- Full dictionary regression coverage exists for ordinary/final frames crossed with marker success/failure at `tests/unit/agents/test_task_buffer_replay.py:309–342`. The bridge regression at `tests/unit/agents/test_stream_bridge.py:227–256` compares actual online content with replay content, checks new sequence fault flags, and verifies cached events stop at the uncertain frame. The final regression at lines 196–224 verifies no live terminal, exactly one stored done, repeated finish idempotence, and independent shared proof outcomes.

The lower-level final regression compares the submitted terminal object with storage; it does not claim that object was delivered online. The separate bridge regression explicitly proves suppression. This distinction is correct.

## Contract interpretation independently assessed

The controller ruling is supportable within the existing contract, rather than an exemption from full payload equality:

1. Spec §2.2 requires identical identity and payload. A fault learned only after a serialized write cannot retroactively change that identity's content. Applying the newly known fault to subsequent allocated frames preserves this requirement while maintaining the ongoing online fault signal. Shared task metadata reports the fault without rewriting prior events.
2. The sole terminal is generated once. CONTRACT-v2 lines 1152–1155 explicitly do not promise its delivery when the cache is unavailable; the failed/unknown acknowledgment makes that final write unconfirmed. Closing live delivery instead of publishing a rewritten terminal is consistent with that allowance. No successful delivery claim or business-status rewrite is introduced.
3. A final transaction that actually committed before acknowledgment loss already contains the prefix, done, and atomic proof. If the attempted incomplete marker also fails, a later strict shared reader can confirm that stored proof under spec §2.3. This is distinct from a producer making a later complete write: its local sticky flag remains set and no later event/complete write occurs. Ordinary append uncertainty still leaves pending/incomplete, since it has no terminal proof.

The wording about online fault flags is therefore read causally for new frames, not as permission to mutate a frame already potentially persisted. For an uncertain terminal, the permitted no-delivered-done path applies. The fix does not introduce a new terminal type or weaken equality.

## New breakage checks

No new Critical/Important breakage found. The private uncertainty flag is initialized per producer and set before the metadata-marker await returns; bridge finish reads it after awaiting lower-level finish. Accepted handoff events are flushed before finalization under the existing publish lock. Disconnect clears queued, not-yet-delivered live frames and wakes the iterator; this is a transport close, not a claim that the queue was delivered. Earlier frames remain replayable in this final-write-uncertainty path, and the terminal remains withheld. The bridge then cancels its internal tasks as in the existing normal finish path.

## Verification and scope limits

Inspected raw fix-round logs: focused **31 passed**; unit **3111 passed, 405 deselected**; lint **All checks passed**; pyright **0 errors, 0 warnings, 0 informations**. No suite rerun was needed: the changed code and focused regression assertions resolve the specific original doubt. Tests use an offline transaction fault seam; this review does not claim actual multi-process or real Valkey integration execution.

Out-of-scope observations: no new defect promoted from untouched code. Tasks 4/5 still must consume the bridge iterator, respect its intentional EOF without done, and recover using strict updates/audit rather than serializing the lower-level done argument themselves. Route authorization, detached business-pump lifecycle, and real deployment validation remain their existing acceptance responsibilities.
