# Private nested adapter signature attribution

Date: 2026-09-30. Current technical snapshot: `b8dee898131a6fbec184c2240255ea78d527f449`. Original SSE base: `e024e6eb56594335308b653176f7f3037b2bf02a`.

Formal exact-signature checking found a literal difference between the `_run_nested` sketch in CONTRACT §4.11 and the implementation: the implementation has the third positional `caller_label` and defaults `version=None`, `parent=None`. This observation is preserved; it is not an exact match to that private sketch.

The acceptance requirement freezes **public** signatures (CONTRACT §1 item 1, P6 §4.12 and the approved plan). CONTRACT §4.11's P4 text explicitly keeps the three-position public `WorkflowRunner` and obtains the child pin through private adaptation using caller_label. Approved P4 progress and plan record the same architecture. The public callable and public registry/port methods still require exact checks. No contract signature or implementation is changed by this attribution.

The entire private method AST is identical to the original SSE base, and the explanatory reconciliation note already exists there. Controller probe ran under the complete final guard, read files/Git only, imported no app module and accessed no database. True exit: **0**, completion `b694db`.

```bash
P6_ALLOW_PG=0 bash /private/tmp/p6-task8-env.sh uv run python - <<'PY'
import ast
import subprocess
from pathlib import Path
from rich.console import Console
base = subprocess.run(['git', 'show', 'e024e6eb56594335308b653176f7f3037b2bf02a:app/workflow/registry.py'], check=True, text=True, capture_output=True).stdout
current = Path('app/workflow/registry.py').read_text()
def method(source: str) -> ast.FunctionDef:
    return next(node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef) and node.name == '_run_nested')
Console().print({'private_method_AST_identical_to_original_SSE_base': ast.dump(method(base), include_attributes=False) == ast.dump(method(current), include_attributes=False), 'base_already_has_reconciliation_note': 'Reconciliation note (private method vs frozen port)' in base})
PY
```

Output: both booleans **True**. A preceding source-only system-Python diagnostic exited **1** because that interpreter lacked rich; it is a setup error, not passing verification or product failure. The corrected complete-wrapper result above is the accepted attribution.

Controller ruling: report this as an inherited nonblocking private-documentation difference; do not claim every symbol in §4 is verbatim. The public freeze has no exception. Remaining cost: a future implementer could misread the private sketch, so a separately reviewed clarification remains a maintenance follow-up. This document does not authorize such a contract edit.
