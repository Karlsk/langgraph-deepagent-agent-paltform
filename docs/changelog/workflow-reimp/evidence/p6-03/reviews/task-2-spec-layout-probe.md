# Task 2 SPEC: canonical source layout probe

- Reviewer: independent Task 2 SPEC seat (`/root/p603_t2_spec`).
- Date: 2026-10-09, Asia/Shanghai.
- Baseline: `be15c24cee82a23755a5b3221af7f9bc519586cb`.
- Candidate: `4273fff5da8998ea316c048272291f5f33439074`.
- Cwd: `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent`.
- Named doubt: `_export_snippet` reads `ui_layout` as a flat node-key map, whereas the existing canvas reads and writes node positions under `ui_layout.nodes`.
- Exact product source snapshot: `../task-2/sources/bfbbbc11d1850ecf5ea208c060c423e591d207e35d078fe5955ff4b8713fe313.txt` (`snippet.py`). Validation source snapshot: `../task-2/sources/3890c4d7dd882c9366f9b084edfdc63d75b13f44a2cca506ff25d2b6ac187ad0.txt`.
- Existing evidence did not answer the doubt: `snippet_fixtures.py:36` supplies a flat layout. No suite was repeated. One guarded, offline Python invocation observed the output; it did not assert success of the implementation.
- Actual command exit: **0**; output below is the observed behavior, demonstrating loss of supplied positions and extra node layout data. No service, DB, network, model, Node instance or client was started.
- This file records the exact invocation and actual tool-returned stdout after the probe. It is a reviewer transcript, not an implementer runner manifest or retrospectively captured pre-command manifest.

## Exact command and complete probe source

```bash
bash -c 'source /private/tmp/p6-03-env.sh; P6_ALLOW_PG=0 uv run python - <<'"'"'PY'"'"'
import json
from app.workflow.snippet import _export_snippet
from app.workflow.snippet_models import SnippetLimits
from app.workflow.validation import ValidationContext
from tests.unit.workflow.snippet_fixtures import ordinary_definition
from rich.console import Console

draft = ordinary_definition()
draft["ui_layout"] = {"nodes": {"before": {"x": 0, "y": 0}, "copy": {"x": 110, "y": 90, "plugin": {"default": None}}, "after": {"x": 320, "y": 180}}, "viewport": {"zoom": 1}}
result = _export_snippet(draft, node_keys=("copy",), ctx=ValidationContext(), limits=SnippetLimits())
Console().print_json(data={"case": "canonical_ui_layout_nodes", "ok": result.report.ok, "exported_layout": result.snippet.layout if result.snippet else None, "expected_layout": draft["ui_layout"]["nodes"]["copy"], "issues": [i.code for i in result.report.issues]})
PY'
```

## Actual complete stdout

```json
{
  "case": "canonical_ui_layout_nodes",
  "ok": true,
  "exported_layout": {},
  "expected_layout": {
    "x": 110,
    "y": 90,
    "plugin": {
      "default": null
    }
  },
  "issues": []
}
```

## Named external source checks

- `agent-web/src/workflow/v2Graph.ts:156` reads `def.ui_layout.nodes?.[dto.key]`.
- `agent-web/src/workflow/v2Graph.ts:250`, `:258`, `:261` merge per-node records and write `next.ui_layout.nodes`.
- `docs/changelog/workflow-reimp/spec-p6-03-snippet-copy-paste.md:98`, `:103` require selected node records and their extra layout fields; workflow layout metadata is excluded.
- The same spec `:230` requires internal relative coordinates and extra layout fields to survive application.
- Candidate `app/workflow/snippet.py:226`, `:234` instead filter the top-level `ui_layout` dictionary. The ordinary copied node `copy` has no top-level entry, so its position is silently discarded.
