# Task 2 source-only handoff (not implementation or acceptance)

Task 1 remains OPEN until fix round re-review; do not start Task 2 based on this note.

- Existing `app/workflow/store.py:_load_version_definition` verifies stored body SHA and identity and does not fall back to current definitions. `_load_validation_context` eagerly visits every root subworkflow and all descendants, so calling it unchanged violates debug scope for unrelated sources/children.
- `app/workflow/api.py:_validate_request_definition` and `_guard_dsl_nodes` inspect every node. `_preview_with_provider_facts` calls the full preview path. Do not use these as target validation then filter errors. Pure `_enforce_python_node_policy`, `_validate_http_node_url`, safe locator helpers and `_provider_ref_report` exist here; when extracting shared helpers, avoid a future api -> node_debug -> api import cycle and retain original old-entry exports/behavior.
- `app/services/llm/provider_service.py:validate_reference_in_session` delegates to existing readonly `load_model_config`; use current request Session, not `validate_reference` which creates a separate session.
- Formal config models are `PythonConfig`, `HTTPConfig`, `LLMConfig`, `ReactConfig`; selected source-only nodes need declarations, not executable admission. Only selected/actually executed child nodes receive policy/config/provider checks, without constructing nodes/clients.
- `app/main.py:_build_tool_resolver` builds the catalog and MCP tool objects with async calls. `mcp_manager.build_tool_catalog/get_mcp_tools` are runtime paths, not prepare facts; do not import app.main or invoke runtime resolver to validate configuration. Inspect the stored MCP configuration and existing readonly facts helpers for admission.
- Task1 final fix report determines default-presence codec, relevant source discovery, serialization representability and target private helper interfaces; read that final report before consuming them. `DebugContext.model_dump(exclude_unset=True)` preserves absent versus explicit iteration_item null.

- Evidence runner for Task2 must snapshot the new host service/test plus the relevant store/provider/security/config/ORM dependencies before each invocation. Task1 runner only covers its engine/schema/unit scope, so reusing it unchanged would omit Task2 sources. Extend source coverage before invoking tests, preserve historical evidence unchanged.

Task1 completed ca162cb; controller docs/evidence commit04fe845. Read final Task1 report Fix round1 consumer section. Standard full debug DTO serialization only; indexed include/exclude has a deferred Minor, exact reproduction in durable reviews/task-1-fix-review.md. Do not conceal or expand its scope; final whole-range reviewer will triage it.
