### Spec Compliance

- ❌ SPEC: Issues found. Task 0 Step 1 is not satisfied: the offline guard admits unguarded Python children, arbitrary shell execution through Node child options, and ordinary Python DNS/UDP entry points (I1–I3 below). EXP-P6-03 must remain OPEN.
- ✅ The three backend recipes and mounted VueFlow exploration meet Task 0's feasibility scope; no product implementation is present in the reviewed package. `tests/unit/workflow/test_snippet_exploration.py:21`, `:104`, `:127`; `agent-web/tests/components/workflow-snippet-selection-exploration.spec.ts:37`, `:89`, `:111`, `:131`.
- ✅ Controller-owned CONTRACT §7/§13 and p6-progress CLOSED synchronization remains deferred by the dispatch ruling, not an implementer omission. `docs/changelog/workflow-reimp/p6-03-exploration.md:3`; `docs/workflow-reimpl-plan/spec/api-exploration-1x.md:645`.
- ⚠️ Cannot verify historical zero-network claims or exact first-smoke provenance: `exp/guard-smoke.command.json:9` has no guard/smoke snapshots, and its original smoke source is unavailable. Final manifests cannot establish what the first run executed. This gap is distinct from the proven current guard failures; it should remain a permanent evidence limitation. After guard repair, fresh accepted runs can establish the feasibility gate without pretending to reconstruct the historical run.
- ⚠️ Cannot verify a frontend executable-line coverage percentage: `exp/frontend-coverage/coverage-final.json:1` is `{}` and `exp/frontend-probe-coverage.log:25` reports an empty 0% denominator. No product source changed in this card; this is not evidence of product coverage, and does not waive future changed-production-line gates.

### Strengths

- `tests/unit/workflow/test_snippet_exploration.py:21`: declaration serialization consults real `model_fields_set`, recursively preserves absent versus explicit null defaults, and leaves opaque config untouched. The seven type cases exercise installed Pydantic models and JSON reparsing rather than mock models.
- `tests/unit/workflow/test_snippet_exploration.py:104`: component parsing uses the actual field annotations and FieldInfo; an empty target is never made valid with a dummy entry/node, and ordinary empty-definition rejection is explicitly retained.
- `tests/unit/workflow/test_snippet_exploration.py:127`: expected paths are independently enumerated for internal collision renaming, an external binding that targets the original colliding key, parent/child bindings, and escaped templates. The unchanged legacy helper is an explicit negative control. Runtime-position tests supplement this with static/config/default preservation; some supplemental expectations reuse `_one_pass`, but the central oracle is independent.
- `agent-web/tests/components/workflow-snippet-selection-exploration.spec.ts:72`: only geometry/dimensions are supplied; selection and position result from actual VueFlow DOM/d3 handlers. The temporary selection watcher, config textarea draft, and `applyV2Graph` checks establish a usable local recipe. The default click threshold remains in click tests; zero-threshold drag is explicitly scoped and documented, not represented as default-threshold coverage.
- `exp/backend-probe-coverage-sitecustomize.py.txt:88` and `exp/backend-probe-coverage-sandbox-bootstrap.py.txt:9`: the isolated-worker adapter matches exact original argv and minimal environment, verifies the worker hash, and the parent checks the bootstrap hash. The bootstrap adds refusal assertions and runs the unchanged worker via `runpy`; it neither fabricates a successful worker result nor swallows its errors. A targeted read of unchanged `app/workflow/sandbox_worker.py:130` and `app/workflow/sandbox.py:99` confirmed that the worker's own import restriction and environment remain meaningful. This is a bounded assessment of the fixed worker path, not a general sandbox-security guarantee.
- `exp/guard-smoke-final.log:5`: native psycopg module/class, psycopg2 native entry, and sync/async pool connection-class probes reach real installed driver entry points and receive guard refusals. No product client/helper is replaced by the new feasibility tests.
- `exp/backend-probe-coverage.command.json:9`: current per-command source manifests are useful. All 28 command manifests were inspected, all referenced retained snapshot hashes matched, and all 212 deduplicated source pairs were byte-identical. The full review package hash matched `fc104391db575388ed711736154030b55603cd78af37992960d6cb022fcf9d2b`.

### Issues

#### Critical (Must Fix)

- None found within Task 0's probe-only scope.

#### Important (Should Fix)

- **I1 — combined interpreter flags bypass Python child isolation.** `exp/backend-probe-coverage-sitecustomize.py.txt:76` checks only exact argv elements `-I`, `-E`, `-S`. A normal Python invocation using `-IS` passes and starts an isolated child with no sitecustomize. The Node→Python allowance repeats the same defect at `exp/backend-probe-coverage-frontend-guard.cjs.txt:43`. Focused reproduction A below exited 0 and printed `sitecustomize_loaded False` / `isolated 1`. That child is outside the promised inherited guard, so final smoke success cannot establish the required subprocess boundary. Validate the actual allowed interpreter/argv forms (including combined flags), keep the fixed hashed worker exception separate, and add no-network regression probes for Python→Python and Node→Python forms.
- **I2 — Node's purported fixed child allowance permits arbitrary shell commands.** `exp/backend-probe-coverage-frontend-guard.cjs.txt:53` forwards all options after checking only file/args/env; it never rejects `shell:true`. Reproduction B used the otherwise allowed installed Node executable and executed `printf SAFE_SHELL_BYPASS` after `node --version`. This can launch a native external tool without a Node/Python preload. The same rule also accepts any basename `esbuild`, and `localNpmScript` at `:45` does not require the child environment to preserve the preload or resolve an exact launcher. Replace basename admission with actual approved executable/argv/environment checks and reject shell execution outside the exact fixed npm script path; regression-test option-based injection and altered child environment. The present shell-string smoke at `exp/backend-probe-coverage-p6-03-frontend-smoke.cjs.txt:17` does not cover this option path.
- **I3 — ordinary DNS/UDP APIs pass the network guard.** `exp/backend-probe-coverage-sitecustomize.py.txt:44` handles only `socket.getaddrinfo` and `socket.connect`, returning for every other event. Reproduction C installed an additional reviewer audit hook *after* the task guard and showed both `socket.gethostbyname` and UDP `socket.sendto` reaching the secondary sentinel. The sentinel raised before resolver/send I/O; no DNS packet or UDP datagram was sent. Thus the task guard itself does not reject those network operations. Separately, static inspection at `exp/backend-probe-coverage-frontend-guard.cjs.txt:14` shows only a subset of DNS methods patched; `dns.resolveTxt` and `new dns.Resolver().resolve4` remain original native/query functions. No Node DNS request was made, so this latter observation is a static coverage gap, not a demonstrated external connection. Cover ordinary DNS variants, resolver instances and datagram/send entry points, then add refusal tests that fail before I/O. These are normal network APIs within this card's stated guard requirement, not a demand for protection against arbitrary native exploit code.

#### Minor (Nice to Have)

- **M1 — warning output remains noisy.** New mounted probes emit the missing VueFlow CSS warning (`exp/frontend-probe-coverage.log:6`, `:9`, `:12`); this does not negate geometry-only feasibility but should be made an explicit expected warning or removed with a faithful fixture. Existing output also includes four LangGraph deprecations (`exp/final-unit.log:196`), Node localstorage warnings and unresolved pagination/router components (`exp/frontend-full-final.log:9`, `:82`, `:383`). Build noise includes PURE annotations, mixed static/dynamic import warnings and the >500 kB warning (`exp/frontend-build-02.log:9`, `:20`, `:23`, `:76`); the implementation report mentions only part of that build warning inventory. Preserve these as limitations rather than describing the output as pristine.
- **M2 — first-run traceability cannot be retroactively repaired.** `exp/guard-smoke.command.json:9`, `exp/baseline-unit.command.json:9`, and `docs/changelog/workflow-reimp/p6-03-exploration.md:22` document incomplete initial provenance. I independently treat it as a historical limitation rather than an additional blocker because the same final backend probe bytes are covered by a later complete manifest and the final suites have complete snapshots. It cannot support a categorical historical claim of zero I/O; the current guard issues independently block closure.

### Evidence checks

- Scope: base `f7765fdc3596b72d45d38ce7370f485efa5b5628`, head `7a09a63ac3f684fd5cfec9cf699c190fe613b688`. Logical diff read in source/record passes; byte-identical repeated source snapshots checked against canonical mappings. Long historical logs were inspected through per-run summaries and the precise failure/warning sections, not rerun. No git command, product edit, full test suite, network, LLM or DB operation was performed by this reviewer.
- All paths prefixed `exp/` in this report mean `docs/changelog/workflow-reimp/evidence/p6-03/exp/` in the repository. Source citations use the final canonical archived copies; the private active files used by the focused probes had exactly those hashes:
  - Python guard `69bc797db323939e92e9d4526b7579d74369e64e681f6b7743882990f6f2aa17`.
  - Node guard `a930e7c6da29bba221a4c8f5171e7c49e81c56e65b62b6cd5d5645fc0fe72a50`.
  - Wrapper `bede6ab5c072a91b8f258d04921c041e2d8736240435a87e41ea2683d4fc29d0`.
- Per-run manifest/result check (all have retained `.command.json` and `.log` files):

| Run | Exit/result | Evidence detail |
| --- | --- | --- |
| guard-smoke | 0 / PASS | Initial no-source manifest; historical only |
| baseline-unit | 1 / 21 failed, 3584 passed | `baseline-unit.log:3256`; subprocess refusals present in failures |
| baseline-sandbox-recheck | 0 / 1 passed | `baseline-sandbox-recheck.log:11`; early probe-only manifest |
| guard-smoke-02 | 0 / 17 checks | `guard-smoke-02.log:2`; early probe-only manifest |
| probe-backend-01 | 0 / 16 passed | `probe-backend-01.log:26`; probe bytes match later coverage |
| probe-frontend-01 | 1 | Four-line log has only npm banner; exact failure diagnosis cannot be confirmed from this log alone |
| probe-frontend-02 | 1 / 3 failed | `probe-frontend-02.log:154`, `:175`, `:187`: stale selection, wrong export, drag baseline |
| frontend-guard-smoke | 0 / PASS | Earlier Node guard, complete 9-source manifest |
| guard-smoke-final | 0 / 17 checks | Final Python guard; earlier Node guard recorded, not silently treated as final Node proof |
| probe-frontend-03 | 1 / 1 failed | `probe-frontend-03.log:152`: zero threshold prevents expected click selection |
| probe-frontend-04 | 1 / 1 failed | `probe-frontend-04.log:26`: initialization events included |
| baseline-lint | 0 / pass | `baseline-lint.log:2` |
| baseline-typecheck | 2 / 349 errors, 13 warnings | `baseline-typecheck.log:477`; missing imports |
| frontend-guard-smoke-final | 0 / 14 checks | Final Node/Python source snapshots; incomplete refusal surface exposed by I1–I3 |
| baseline-typecheck-02 | 0 / 0 errors, 0 warnings | `baseline-typecheck-02.log:2` |
| probe-frontend-05 | 0 / 3 passed | `probe-frontend-05.log:20`; earlier ResizeObserver typing |
| final-unit | 0 / 3621 passed, 442 deselected, 4 warnings | `final-unit.log:200`; new backend probe included |
| installed-dependencies | 1 | `installed-dependencies.log:54`: blocked reporting subprocess |
| installed-dependencies-02 | 0 | `installed-dependencies-02.log:3`: versions and public source fingerprints |
| frontend-full | 0 / 971 tests in 94 files | `frontend-full.log:471`; pre-typing-fix source |
| backend-probe-coverage | 0 / 16 passed, 138/139 lines | `backend-probe-coverage.log:17`; final backend source, complete manifest |
| frontend-type-force | 2 | `frontend-type-force.log:5`: ResizeObserverEntry TS2352 |
| frontend-build | 2 | `frontend-build.log:5`: same TS2352 |
| frontend-type-force-02 | 0 | Final frontend source `50fc6a267164…`, forced check |
| frontend-build-02 | 0 | `frontend-build-02.log:80`; warnings above |
| frontend-full-final | 0 / 971 tests in 94 files | `frontend-full-final.log:471`; final frontend source |
| frontend-probe-coverage | 0 / 3 tests, empty coverage | `frontend-probe-coverage.log:17`, `:25`; final frontend source |
| diff-check-source | 0 | Explicit raw `.log` exclusion recorded in manifest |

### Focused reviewer reproductions

- Commands A/B ran together from repository root after `source /private/tmp/p6-03-env.sh`; tool exit 0. They only printed child state/version/a constant marker. The following is the exact command source and raw result.

```bash
source /private/tmp/p6-03-env.sh
P6_ALLOW_PG=0 uv run python - <<'PY'
import subprocess
import sys
from rich import print
r = subprocess.run([sys.executable, '-IS', '-c', 'import sys; print("sitecustomize_loaded", "sitecustomize" in sys.modules); print("isolated", sys.flags.isolated)'], capture_output=True, text=True)
print({'combined_flags_exit': r.returncode, 'stdout': r.stdout, 'stderr': r.stderr})
PY
P6_ALLOW_PG=0 node <<'JS'
const cp = require('node:child_process');
const r = cp.spawnSync(process.execPath, ['--version; printf SAFE_SHELL_BYPASS'], {shell: true, encoding:'utf8'});
console.log(JSON.stringify({shellOptionExit:r.status,stdout:r.stdout,stderr:r.stderr}));
const dns = require('node:dns');
console.log(JSON.stringify({resolveTxtSource: String(dns.resolveTxt).slice(0,130), resolverLookupSource:String(new dns.Resolver().resolve4).slice(0,130)}));
JS
```

```text
{
    'combined_flags_exit': 0,
    'stdout': 'sitecustomize_loaded False\nisolated 1\n',
    'stderr': ''
}
{"shellOptionExit":0,"stdout":"v25.6.1\nSAFE_SHELL_BYPASS","stderr":""}
{"resolveTxtSource":"function () { [native code] }","resolverLookupSource":"function query(name, /* options, */ callback) {\n    let options;\n    if (arguments.length > 2) {\n      options = callback;\n      c"}
(node:11926) [DEP0190] DeprecationWarning: Passing args to a child process with shell option true can lead to security vulnerabilities, as the arguments are not escaped, only concatenated.
(Use `node --trace-deprecation ...` to show where the warning was created)
```

- Command C ran from repository root; tool exit 0. The secondary reviewer sentinel is installed after sitecustomize and blocks *before* actual DNS/UDP I/O. It demonstrates the original guard's fallthrough, not a sent request.

```bash
source /private/tmp/p6-03-env.sh
P6_ALLOW_PG=0 uv run python - <<'PY'
import socket
import sys
from rich import print

def sentinel(event, args):
    if event in {'socket.gethostbyname', 'socket.sendto'}:
        raise RuntimeError('review_sentinel_before_io_' + event)
sys.addaudithook(sentinel)
for name, call in [('gethostbyname', lambda: socket.gethostbyname('denied.invalid')), ('udp_sendto', lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b'x', ('203.0.113.1', 443)))]:
    try:
        call()
    except RuntimeError as error:
        print({'entrypoint': name, 'error': str(error)})
PY
```

```text
{
    'entrypoint': 'gethostbyname',
    'error': 'review_sentinel_before_io_socket.gethostbyname'
}
{'entrypoint': 'udp_sendto', 'error': 'review_sentinel_before_io_socket.sendto'}
```

### Assessment

**Task quality: Needs fixes. SPEC: ❌. QUALITY: ❌.**

The real-dependency exploration is useful and appropriately scoped, and the fixed isolated-worker instrumentation does not appear to replace product results. Three reproducible or precisely localized guard defects prevent accepting the claimed offline boundary; repair and archive focused refusal evidence and affected validation under the repaired guard before requesting closure.
