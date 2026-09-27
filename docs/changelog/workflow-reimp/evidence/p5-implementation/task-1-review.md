### Spec Compliance

- ❌ Issues found: `app/workflow/graph_builder.py:711` calls the task normalizer for every workflow kind. The frozen P5 contract reserves `validate_inputs` and its normalization rules for task; a chat definition has `inputs=[]` and later receives the private `{query, history}` payload, which this call rejects as extra fields. Dispatch by `defn.kind` so only task uses this normalizer, with the chat path supplied by its assigned P5 task.
- ⚠️ Cannot verify from this Task 1 diff: endpoint 422 projection and registry output checks belong to later TC-P5-01 tasks; the controller should review those changes when they arrive.

### Strengths

- `app/workflow/outputs_contract.py:14` preserves the frozen `FieldError` shape; `app/workflow/outputs_contract.py:86` and `app/workflow/outputs_contract.py:92` preserve the two public signatures.
- `app/workflow/outputs_contract.py:57` shares recursive presence, extra-key, and type rules; `app/workflow/outputs_contract.py:78` sorts dotted paths. `app/workflow/outputs_contract.py:105` detaches normalized caller values, and `tests/unit/workflow/test_outputs_contract.py:37` checks default isolation.
- `tests/unit/workflow/test_outputs_contract.py:57` and `tests/unit/workflow/test_outputs_contract.py:87` cover scalar boundaries, nested errors, and validator non-mutation. The implementer reports a clean targeted run, 2,861 passing unit tests, lint, and typecheck.

### Issues

#### Critical (Must Fix)

- None.

#### Important (Should Fix)

- `app/workflow/graph_builder.py:711`: Initial state construction applies task field validation unconditionally. With chat's empty declared inputs, its required private `query` and `history` keys become `unexpected field` errors, and no chat-specific input/history placement is possible through this path. Restrict this call to task and route chat through its dedicated normalizer when implemented.

#### Minor (Nice to Have)

- None.

### Assessment

**Task quality:** Needs fixes

**Reasoning:** The field checker is cohesive and the task cases are well tested, but the new integration call does not honor the task-only boundary. The focused call-site check found that `app/workflow/registry.py:297` reaches this builder without a kind split. No tests were rerun; the reported test evidence is complete and clean.

### Scoped re-review — `56e4551`

- **Spec Compliance:** ✅ The prior Task 1 issue is resolved. `app/workflow/graph_builder.py:710` dispatches on `defn.kind`, so only task calls `_normalize_task_inputs`; chat takes the separate temporary path at `app/workflow/graph_builder.py:690`. Task 3 explicitly owns the later `{query, history}` chat payload.
- **Task Quality:** Approved for the reviewed Task 1 boundary. `tests/unit/workflow/test_graph_builder.py:583` proves chat does not invoke the task normalizer, and `tests/unit/workflow/test_graph_builder.py:593` covers the temporary nonempty-payload guard. The updated implementer report records 118 passing targeted tests, 2,863 passing unit tests, clean lint/typecheck, and a corrected RED selection after one selector typo. No tests were rerun for this scoped review.
