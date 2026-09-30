# Mandatory backend environment handoff

Use all values below for every backend test, coverage, compile/import smoke and make check command. Verify the tokenizer directory exists before launching tests. Do not substitute a partial environment or infer values from a default shell.

```bash
APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p6-uv-cache TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache
```

The directory has already served passing final Task 5 and Task 6 runs. `UV_OFFLINE` only controls uv; it does not prohibit tokenizer/model library network access. Omitting TIKTOKEN_CACHE_DIR previously attempted HTTPS during collection. Such attempts are an incident, never valid RED or offline acceptance evidence. Preserve raw command output before any rerun; use distinct log names per attempt and retain true exit codes.

PostgreSQL integration adds the private `/private/tmp/p6-01a-test-env.sh` configuration without printing credentials; retain exact URL/live-identity guards and the existing isolated test resource. Do not infer authorization to access any other DB. Successful real PostgreSQL integration is distinct from the unit zero-external-network constraint.

Run heavy frontend and backend suites sequentially. Frontend final full command uses `npm test -- --maxWorkers=2`, with baseline warning categories recorded separately.
