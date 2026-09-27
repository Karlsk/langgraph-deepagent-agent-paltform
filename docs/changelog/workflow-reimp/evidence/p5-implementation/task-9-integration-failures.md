# Task 9 full integration diagnosis

Command: `uv run pytest -m integration tests/integration/workflow tests/integration/agents` with authorized offline environment and guarded disposable PostgreSQL URL. Result: **338 passed, 15 failed, 16 errors** (79.02 s). Credentials excluded. Raw local log: `/private/tmp/p5-task9-integration.log`.

## Causes and proposed minimal test migrations (not applied)

1. `test_history_reset.py`: 16 setup errors plus `test_reset_fixture_replaces_conflicting_ambient_before_connection` fail because `AgentApp` now maps `workflow_version` while guarded fixture remains at v8. Proposed module-local fixture wraps existing guarded `isolated_engine`, upgrades to w9 before seeding and downgrades back to incoming v8 after each test. No change to shared historical-migration fixture, no production reset changes, no removal of preservation assertions.
2. `test_p3_chat_audit.py`: graph construction fails `workflow AgentApp has no version pin`. Legacy fixture injects forbidden chat `inputs.messages`. Proposed real published child and root snapshots, explicit root `outputs.answer`, published pin supplied to graph/App; retain root/child lineage/status/session/trace assertions, replace whole transcript audit assertions with per-turn `input.query`, preserve full/window history injection through explicit references where needed.
3. `test_p3_langfuse_offline.py` (two parameters): same obsolete no-pin/full-messages chat setup. Proposed publish child, pin it in a valid chat root with terminal answer projection, publish root and supply pin. Keep real SDK/offline-exporter/fake-LLM, span ancestry, tokens, ownership and invoke/stream assertions unchanged.
4. `test_save_workflow.py::test_saved_workflow_executes_through_lazy_compilation`: old execute wrapper `{input:{query:...}}` now correctly returns 422. Use direct `{query:...}` and assert P5 `{outputs,run_id,workflow_version,duration_ms}` plus deprecation header; preserve actual lazy graph execution/output projection assertion.
5. `test_store_roundtrip.py` (nine tests): shared chat fixture marks HTTP node `is_answer=true`, forbidden by P5. Move marker to its existing LLM node and update assertion location; preserve all roundtrip fields, nested result contract, table counts, versioning, immutable uniqueness and backfill checks.
6. `test_sync_api.py::test_valid_empty_json_shapes_remain_loadable`: empty chat outputs without an Answer outlet now correctly fails save validation. Mark its existing LLM node `is_answer=true`; preserve empty collection checks and authoritative sync behavior.

## Exact failures

```
FAILED tests/integration/workflow/test_history_reset.py::test_reset_fixture_replaces_conflicting_ambient_before_connection
FAILED tests/integration/workflow/test_p3_chat_audit.py::test_chat_turns_and_stream_persist_owned_nested_run_trees
FAILED tests/integration/workflow/test_p3_langfuse_offline.py::test_actual_async_chatgraph_retains_sdk_ancestor_through_threadpool[False]
FAILED tests/integration/workflow/test_p3_langfuse_offline.py::test_actual_async_chatgraph_retains_sdk_ancestor_through_threadpool[True]
FAILED tests/integration/workflow/test_save_workflow.py::test_saved_workflow_executes_through_lazy_compilation
FAILED tests/integration/workflow/test_store_roundtrip.py::test_save_load_roundtrip_preserves_all_fields
FAILED tests/integration/workflow/test_store_roundtrip.py::test_save_writes_three_tables_and_snapshot
FAILED tests/integration/workflow/test_store_roundtrip.py::test_save_writes_disk_mirror_loadable_as_dsl
FAILED tests/integration/workflow/test_store_roundtrip.py::test_second_save_bumps_version_and_snapshots
FAILED tests/integration/workflow/test_store_roundtrip.py::test_save_version_snapshot_inserts_next_version
FAILED tests/integration/workflow/test_store_roundtrip.py::test_workflow_version_unique_constraint
FAILED tests/integration/workflow/test_store_roundtrip.py::test_load_corrupted_definition_raises_value_error
FAILED tests/integration/workflow/test_store_roundtrip.py::test_backfill_dispatches_dsl_file_to_three_tables
FAILED tests/integration/workflow/test_store_roundtrip.py::test_backfill_is_idempotent_across_restarts
FAILED tests/integration/workflow/test_sync_api.py::test_valid_empty_json_shapes_remain_loadable
ERROR tests/integration/workflow/test_history_reset.py::test_dry_run_changes_no_rows_or_files
ERROR tests/integration/workflow/test_history_reset.py::test_apply_preserves_business_and_other_modules
ERROR tests/integration/workflow/test_history_reset.py::test_preflight_blocks_without_deleting[malformed_output]
ERROR tests/integration/workflow/test_history_reset.py::test_preflight_blocks_without_deleting[falsey_config]
ERROR tests/integration/workflow/test_history_reset.py::test_preflight_blocks_without_deleting[missing_edge_target]
ERROR tests/integration/workflow/test_history_reset.py::test_preflight_blocks_without_deleting[old_pin]
ERROR tests/integration/workflow/test_history_reset.py::test_preflight_blocks_without_deleting[pin_one]
ERROR tests/integration/workflow/test_history_reset.py::test_preflight_blocks_without_deleting[missing_child]
ERROR tests/integration/workflow/test_history_reset.py::test_failure_after_deletes_rolls_back_entire_transaction
ERROR tests/integration/workflow/test_history_reset.py::test_reset_refreshes_stale_identity_map
ERROR tests/integration/workflow/test_history_reset.py::test_mirror_error_is_postcommit_and_retryable
ERROR tests/integration/workflow/test_history_reset.py::test_cli_subprocess_uses_temporary_mirror_root
ERROR tests/integration/workflow/test_history_reset.py::test_commit_failure_rolls_back_history_and_baselines
ERROR tests/integration/workflow/test_history_reset.py::test_verification_failure_rolls_back
ERROR tests/integration/workflow/test_history_reset.py::test_postcommit_sync_outage_keeps_baseline
ERROR tests/integration/workflow/test_history_reset.py::test_apply_reports_impact_before_mutations
```


## Resolution

Controller authorized the six-file migration after this diagnosis. All migrations completed without production changes. Backfill YAML also needed a legal LLM Answer; the isolated save API test application needed production's existing deprecation middleware. Final full integration: **369 passed**, 95.51 s. Guarded DB identity verified and revision restored to **v8d4b0f5c3e2**. See task-9-report.md for exact commands and evidence.
