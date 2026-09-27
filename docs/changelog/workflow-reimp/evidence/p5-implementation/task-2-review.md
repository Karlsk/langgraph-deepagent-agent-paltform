### Spec Compliance

- ❌ Issues found: two request-boundary gaps in TC-P5-01/02. Explicit JSON `null` is accepted as an empty object (`app/workflow/api.py:616`), and the frozen always-present `/execute` deprecation header is absent when request processing fails before entering the endpoint (`app/workflow/api.py:577`).
- ✅ The authorized scope additions are narrow: definition preflight occurs under the same selection lock (`app/services/agents/workflow_bridge.py:107–115`), and old tests are migrated to the approved response shape and direct input semantics.
- ⚠️ Full P5 chat, publish, and App pin requirements belong to later tasks and are not judged here. Reported project gates were inspected as evidence, not rerun.

### Strengths

- `app/services/agents/workflow_bridge.py:111` checks kind and inputs against the selected definition before loading its detached version closure. Scoped registry lookup fixes the root version after releasing the ID lock (`app/workflow/registry.py:501–543`), so subsequent publication does not change the definition actually executed.
- `app/workflow/api.py:584–643` shares validation and execution across both routes, rejects chat before run creation, and returns field issues without submitted values. Authentication dependencies and separate rate-limit keys remain on both route functions (`app/workflow/api.py:536–574`).
- `app/workflow/registry.py:313–317` validates projected outputs before result construction and audit completion (`app/workflow/registry.py:344`). `tests/unit/workflow/test_registry_recorder.py:154` verifies failed result and recorder completion; `tests/unit/workflow/test_api_tasks.py:39` verifies that rejected fields create no audit row.
- `tests/unit/workflow/test_api_tasks.py:54` verifies a declared `input` key is preserved and the selected version matches response and persisted run. Failure responses keep serialized, redacted logs while replacing the public execution error with a generic summary (`app/workflow/api.py:659–676`).

### Issues

#### Critical (Must Fix)

- None.

#### Important (Should Fix)

- **[P2] `app/workflow/api.py:616` — Explicit JSON null bypasses object validation.** Both route parameters map a JSON `null` to `None`, then `_run_task` replaces it with `{}`. A task with no required inputs therefore starts and succeeds for a non-object body; a task with required inputs produces missing-field errors rather than the malformed-object issue. CONTRACT §4.16 and Spec-P5 §4 require the body to be the inputs object, and this task explicitly implements non-object rejection. Preserve any intended omitted-body behavior separately, but reject explicit JSON `null` with the same structured 422 as other non-objects before starting a run. Add regressions on both routes using an empty-input task and assert no audit row.

- **[P2] `app/workflow/api.py:577` — Deprecation headers do not cover all responses.** Headers are added only after `_run_task` returns. Authentication dependency failures, malformed JSON rejected by FastAPI, and rate-limit failures raised by the decorator never enter this function and therefore omit `Deprecation: version="workflow.execute"` (and configured Sunset). This violates CONTRACT §4.16 / Spec-P5 §4's explicit “always” requirement. Apply the compatibility headers at a response boundary covering these early failures, and test at least authentication, malformed JSON, and throttled responses. The existing tests cover only responses returned from `_run_task`.

#### Minor (Nice to Have)

- None.

### Assessment

**Task quality:** Needs fixes.

**Reasoning:** Definition selection, validation, output failure auditing, and the shared task service are well structured. Two concrete HTTP boundary cases remain outside the current tests and violate the frozen API behavior.

**Checks:** Read the supplied diff and implementer report; the first combined tool output was truncated, so its missing diff portion was retrieved. No tests or git commands were run. Focused outside-diff checks were limited to (1) the named selection-after-lock-release risk: registry scoped selection/lookup and store lock; (2) audit-finalization placement: the cut-off registry function tail; (3) response redaction/error-header risk: API envelope/log helpers, input validator messages, and main/error-handler registrations. The only written file is this requested review report.

## Scoped re-review — 127c6c2..b2eb048

### Spec Compliance

- ✅ Both previously reported Important findings are resolved within this scoped review.
- `app/workflow/api.py:646` preserves explicit JSON `null` when request bytes are present, allowing the existing object preflight to reject it before execution. An actually omitted body still becomes `{}`. `tests/unit/workflow/test_api_tasks.py:98–108` checks structured 422 and zero persisted runs for explicit null on both `/tasks` and `/execute`.
- `app/workflow/api.py:87–117` moves compatibility headers to an ASGI response-start wrapper, covering auth/dependency, JSON parsing, and decorator-generated 429 responses without endpoint invocation. Exact POST path matching allows one workflow ID segment followed by `/execute`, optionally under the configured API prefix; `/tasks`, other methods, suffixes, and additional path segments pass through untouched. Existing header values are replaced once, and Sunset remains conditional on fixed-date configuration.
- `app/main.py:116–124` installs the wrapper in the actual host. `tests/unit/workflow/test_api_execute_split.py:71–94` provides focused auth/Sunset, malformed JSON, and rate-limit regressions.

### Task Quality

**Approved for the two reviewed findings.** The fixes close the specific request-boundary defects without modifying execution selection or audit semantics. No new blocking issue was found in the fix diff.

**Checks:** Read the fix diff once and the updated implementer report, which records five RED failures, five GREEN passes, and passing final unit/lint/typecheck gates. No tests, git commands, or outside-diff code checks were run. This is a scoped finding-closure review, not a new whole-task or branch review.
