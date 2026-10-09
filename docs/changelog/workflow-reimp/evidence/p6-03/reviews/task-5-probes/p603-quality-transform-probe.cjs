'use strict';
const fs = require('node:fs');
const Module = require('node:module');
const crypto = require('node:crypto');
const root = '/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent';
const ts = require(root + '/agent-web/node_modules/typescript');
const axios = require(root + '/agent-web/node_modules/axios/dist/node/axios.cjs');
const notices = []; let token = 'first';
const auth = { getUserToken: () => token, clearAuth: () => { throw new Error('unexpected auth write'); } };
function load(relative, mocks) {
  const path = root + '/' + relative;
  const source = fs.readFileSync(path, 'utf8');
  const m = new Module(path, module);
  m.filename = path; m.paths = Module._nodeModulePaths(root + '/agent-web');
  m.require = id => Object.hasOwn(mocks, id) ? mocks[id] : require(id);
  m._compile(ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, esModuleInterop: true }}).outputText, path);
  return m.exports;
}
const parser = load('agent-web/src/workflow/v2Snippet.ts', {});
const requests = load('agent-web/src/utils/request.ts', { axios, 'element-plus': { ElMessage: { error: text => notices.push(text) } }, '@/utils/authStorage': auth, '@/composables/useAuth': { refreshUserToken: () => { throw new Error('unexpected refresh'); }, resetAuthState: () => { throw new Error('unexpected reset'); } } });
const api = load('agent-web/src/api/workflow.ts', { '@/utils/authStorage': auth, '@/workflow/v2Snippet': parser, '@/utils/request': requests, '@/utils/sse': {} });
(async () => {
  const results = [];
  for (const invalidator of ['none', 'already-aborted', 'after-transform-abort', 'after-transform-token']) {
    token = 'first'; notices.length = 0;
    const controller = new AbortController(); const order = [];
    requests.default.defaults.adapter = config => {
      if (invalidator === 'already-aborted') controller.abort();
      if (invalidator.startsWith('after-transform')) queueMicrotask(() => queueMicrotask(() => {
        order.push('invalidate');
        if (invalidator === 'after-transform-abort') controller.abort(); else token = 'second';
      }));
      return Promise.resolve({ config, status: 200, statusText: 'OK', headers: {}, data: '{"code":200,"message":"ok","data":{"unsafe":9007199254740993}}' });
    };
    const originalParse = parser.parseSnippetJson;
    parser.parseSnippetJson = text => { order.push('parse'); return originalParse(text); };
    let error;
    try { await api.exportWorkflowSnippet('x', { workflow_id: 'x' }, ['x'], controller.signal); } catch (e) { order.push('rejected'); error = { name: e.name, message: e.message, axios: axios.isAxiosError(e), hasConfig: !!e.config }; }
    parser.parseSnippetJson = originalParse;
    results.push({ invalidator, order, aborted: controller.signal.aborted, token, notices: [...notices], error });
  }
  console.log(JSON.stringify(results, null, 2));
  if (!results.find(x => x.invalidator === 'after-transform-abort').notices.length) process.exitCode = 1;
})();
