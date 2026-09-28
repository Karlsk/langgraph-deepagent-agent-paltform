# P6-01A backend review fixes

Scope: React `provider_ref` admission on preview and PUT, safe location of registered fixed input ports, and real-route preview authentication and independent rate limiting. No frontend files are part of this change.

The new provider/port tests were run before the production edit. They failed as expected: React missing and disabled providers were accepted (`200` instead of `422`), while `user_prompt` and `system_prompt` were reported as `nodes/0/inputs/*`. The initial full unit run then found 15 assertions in the existing `test_fix01_invalid_ref_positions_real_put` matrix that still expected every fixed input port to be hidden. Those assertions now expect the known port and retain `*` for nested arbitrary segments. The original failure output is preserved in `unit-initial.log` (`15 failed, 3029 passed`).

Final checks from this checkout:

| Command | Result | Log |
| --- | --- | --- |
| `uv run pytest -q tests/unit/workflow/test_api_validation.py tests/unit/workflow/test_api_auth.py` | 43 passed | `focused.log` |
| `uv run pytest -q tests/unit/workflow/test_api.py -k test_fix01_invalid_ref_positions_real_put` | 50 passed | `focused-legacy.log` |
| `uv run pytest -m unit` | 3046 passed, 405 deselected | `unit.log` |
| `make lint` | All checks passed | `lint.log` |
| `make typecheck` | 0 errors, 0 warnings | `typecheck.log` |

The host has no cached tiktoken encoding and network access is disabled. `uv` used `UV_CACHE_DIR=/tmp/uv-cache-p6`, and pytest used `PYTHONPATH=$PWD/docs/changelog/workflow-reimp/evidence/p6-01a/review-fixes-backend/offline_bootstrap:$PWD`. The committed `offline_bootstrap/sitecustomize.py` substitutes a byte-counting encoding only for this offline test process so import-time tokenizer initialization cannot download data. These results verify workflow routing and persistence without testing real tiktoken token counts. The bootstrap is outside application and test source paths.
