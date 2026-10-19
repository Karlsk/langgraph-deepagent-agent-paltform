// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import Inspector from '@/views/workflow/panel/VariableInspector.vue'
import { richWorkflow } from '../fixtures/workflow-v2'
import type { WorkflowRunDetail } from '@/api/workflow'
import type { InspectionTarget } from '@/workflow/variableInspection'
const wrappers: VueWrapper[] = []
const target: InspectionTarget = { workflowId: 'rich', rootRunId: 'root', runId: 'root', instance: { runId: 'root', kind: 'audit', id: '11' } }
const run = (): WorkflowRunDetail => ({ id: 1, run_id: 'root', workflow_id: 'rich', root_run_id: 'root', workflow_version: 6, status: 'success', duration_ms: 0, node_count: 2, error_message: null, created_by: null, created_at: '', input_data: {}, output_data: { root: 'WRONG' }, execution_logs: [], output_json: '{}', definition_snapshot: 'DO_NOT_READ', nodes: [{ id: 11, run_id: 'root', node_key: 'fetch', node_type: 'python', status: 'success', iteration_index: 0, attempt: 1, sub_run_id: null, inputs: { item: 0 }, outputs: { zero: 0, flag: false, nil: null, empty: '', masked: '***REDACTED***', object: { 'a.b': [0, null] } } }, { id: 12, run_id: 'root', node_key: 'fetch', node_type: 'python', status: 'success', iteration_index: 1, attempt: 2, sub_run_id: null, outputs: { zero: 2 } }] })
const copy = vi.fn().mockResolvedValue(undefined)
beforeEach(() => { copy.mockClear(); Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: copy } }) })
afterEach(() => { wrappers.splice(0).forEach(w => w.unmount()) })
function render(values = true) { const w = mount(Inspector, { props: { definition: richWorkflow, catalog: null, descriptors: null, view: values ? 'values' : 'declarations', target: values ? target : null, detail: values ? run() : null, currentRevision: 1, catalogUsable: false } }); wrappers.push(w); return w }
async function select(w: VueWrapper, side: string, path: string[]) { const buttons = w.findAll('[data-testid="inspect-select"]'); const button = buttons.find(b => b.attributes('data-side') === side && b.attributes('data-path') === JSON.stringify(path)); expect(button).toBeDefined(); await button!.trigger('click') }
it('shows declarations with provisional authority, grouped searchable metadata and no default values', async () => {
  const w = render(false)
  expect(w.text()).toContain('暂定')
  expect(w.text()).toContain('config')
  expect(w.text()).not.toContain('API_TOKEN')
  await w.get('[data-testid="inspection-search"]').setValue('query')
  expect(w.findAll('[data-testid="declaration-row"]').every(row => row.text().includes('query'))).toBe(true)
})
it('copies exactly a selected falsy, null or empty string and reports contract differences', async () => {
  const w = render()
  await w.get('[data-testid="inspect-expand-outputs"]').trigger('click')
  for (const [key, expected] of [['zero', '0'], ['flag', 'false'], ['nil', 'null'], ['empty', '""'], ['masked', '"***REDACTED***"']]) {
    await select(w, 'outputs', [key!])
    expect(w.get('[data-testid="inspection-value"]').text()).toBe(expected)
    await w.get('[data-testid="inspection-copy"]').trigger('click')
    await flushPromises()
    expect(copy).toHaveBeenLastCalledWith(expected)
  }
  expect(w.text()).toContain('契约差异')
  expect(w.text()).toContain('轮次 0')
  expect(w.text()).toContain('attempt 1')
})
it('invalidates the previous selection when changing invocation and never picks its same-named field', async () => {
  const w = render(); await w.get('[data-testid="inspect-expand-outputs"]').trigger('click'); await select(w, 'outputs', ['zero'])
  await w.setProps({ target: { ...target, instance: { runId: 'root', kind: 'audit', id: '12' } } })
  expect(w.get('[data-testid="inspection-selected-status"]').text()).toContain('失效')
  expect(w.find('[data-testid="inspection-value"]').exists()).toBe(false)
  expect(w.get('[data-testid="inspection-copy"]').attributes('disabled')).toBeDefined()
  await select(w, 'outputs', ['zero']); expect(w.get('[data-testid="inspection-value"]').text()).toBe('2')
})
it('keeps a disappeared field invalid without fallback to run data or defaults', async () => {
  const w = render(); await w.get('[data-testid="inspect-expand-outputs"]').trigger('click'); await select(w, 'outputs', ['zero'])
  const next = run(); delete next.nodes![0]!.outputs!.zero; await w.setProps({ detail: next })
  expect(w.get('[data-testid="inspection-selected-status"]').text()).toContain('失效')
  expect(w.text()).not.toContain('WRONG'); expect(w.text()).not.toContain('DO_NOT_READ')
  expect(w.get('[data-testid="inspection-copy"]').attributes('disabled')).toBeDefined()
})
it('does not correlate a live execution by node key or read another workflow as current declarations', async () => {
  const w = render(); await w.setProps({ target: { ...target, instance: { runId: 'root', kind: 'execution', id: '11' } } })
  expect(w.text()).toContain('无法确定'); expect(w.findAll('[data-testid="inspect-select"]')).toHaveLength(0)
  await w.setProps({ target: { ...target, workflowId: 'child' }, detail: { ...run(), workflow_id: 'child' } })
  expect(w.text()).toContain('当前根目录不适用')
})
it('can inspect nested arrays with literal dotted keys using only returned data', async () => {
  const w = render(); await w.get('[data-testid="inspect-expand-outputs"]').trigger('click')
  await w.findAll('[data-testid="inspect-expand"]').find(b => b.attributes('data-path') === JSON.stringify(['object']))!.trigger('click')
  await w.findAll('[data-testid="inspect-expand"]').find(b => b.attributes('data-path') === JSON.stringify(['object', 'a.b']))!.trigger('click')
  await select(w, 'outputs', ['object', 'a.b', '1'])
  expect(w.get('[data-testid="inspection-value"]').text()).toBe('null')
})
it('can reveal additional returned fields while a name search hides the first batch', async () => {
  const w = render(); const next = run(); next.nodes![0]!.outputs = Object.fromEntries(Array.from({ length: 150 }, (_, index) => [`key${index}`, index])); await w.setProps({ detail: next })
  await w.get('[data-testid="inspect-expand-outputs"]').trigger('click'); await w.get('[data-testid="inspection-search"]').setValue('key149')
  const more = w.findAll('button').find(button => button.text() === '继续显示已返回字段')
  expect(more).toBeDefined(); await more!.trigger('click'); await select(w, 'outputs', ['key149'])
  expect(w.get('[data-testid="inspection-value"]').text()).toBe('149')
})
