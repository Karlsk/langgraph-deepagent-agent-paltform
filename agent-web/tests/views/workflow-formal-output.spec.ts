// @vitest-environment happy-dom
import { advancedValue } from '../helpers/bindingEditor'
import { beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import descriptors from '../fixtures/node-descriptors.json'
import { createBlankWorkflow } from '@/workflow/v2Model'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), saveWorkflow: vi.fn(), validateWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn(), exportWorkflowSnippet: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('vue-router', () => ({ useRoute: () => ({ name: 'workflow-design', params: { workflowId: 'formal' }, query: {} }), useRouter: () => ({ replace: vi.fn() }), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: Object.assign(vi.fn(), { warning: vi.fn() }), ElMessageBox: { confirm: vi.fn().mockResolvedValue(true) } }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: { props: ['nodes', 'edges'], emits: ['pane-context-menu', 'connect', 'select-node', 'delete-nodes', 'selection-change'], template: '<div />' } }))
beforeEach(() => {
  vi.clearAllMocks()
  const d = createBlankWorkflow('formal', 'task')
  d.nodes = [{ key: 'llm', type: 'llm', name: 'LLM', config: {}, inputs: { user_prompt: 'hello' }, outputs: [], is_answer: false }]
  d.entry_point = 'llm'
  api.getWorkflow.mockResolvedValue(d)
  api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true })
  api.listNodeDescriptors.mockResolvedValue(structuredClone(descriptors))
})
const mountView = () => mount(WorkflowDesignerView, { global: { stubs: { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } } } })
const draft = (w: ReturnType<typeof mountView>) => JSON.parse((w.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
async function add(w: ReturnType<typeof mountView>) {
  w.getComponent(WorkflowCanvas).vm.$emit('pane-context-menu', { clientX: 1, clientY: 2, flowPosition: { x: 440, y: 120 } })
  await flushPromises()
  await w.get('[data-testid="ctx-item-add-node"]').trigger('click')
  await w.get('[data-testid="node-picker-item-output"]').trigger('click')
  await flushPromises()
  return draft(w).nodes.at(-1)
}
it('palette创建真实UUID output，布局仅存位置，连线消费真实key', async () => {
  const w = mountView(); await flushPromises()
  const out = await add(w)
  expect(out.type).toBe('output')
  expect(out.key).toMatch(/^[0-9a-f-]{36}$/)
  expect(out.config).toEqual({})
  expect(draft(w).ui_layout.nodes[out.key]).toEqual({ x: 440, y: 120 })
  expect(draft(w).ui_layout.outputs).toBeUndefined()
  w.getComponent(WorkflowCanvas).vm.$emit('connect', { source: 'llm', target: out.key }); await flushPromises()
  expect(draft(w).edges).toContainEqual({ source: 'llm', target: out.key, condition: null, label: null })
  expect(api.validateWorkflow).not.toHaveBeenCalled()
  w.getComponent(WorkflowCanvas).vm.$emit('connect', { source: out.key, target: 'llm' }); await flushPromises()
  expect(draft(w).edges).toHaveLength(1)
})
it('绑定summary→response写正式inputs；无效JSON阻止关闭而保留文本', async () => {
  const w = mountView(); await flushPromises()
  const out = await add(w)
  w.getComponent(WorkflowCanvas).vm.$emit('select-node', out.key); await flushPromises()
  await w.get('[data-testid="inputs-new-key"]').setValue('summary')
  await w.get('[data-testid="inputs-add"]').trigger('click'); await flushPromises()
  await advancedValue(w, 'inputs-summary', JSON.stringify({ ref: ['nodes', 'llm', 'outputs', 'response'] })); await flushPromises()
  expect(draft(w).nodes.at(-1).inputs.summary).toEqual({ ref: ['nodes', 'llm', 'outputs', 'response'] })
  expect(draft(w).outputs[0]).toMatchObject({ key: 'summary', type: 'str', required: true })
  await advancedValue(w, 'inputs-summary', '{bad')
  expect(w.get('[data-testid="node-config-close"]').attributes('disabled')).toBeDefined()
  expect((w.get('[data-testid="inputs-summary"]').element as HTMLTextAreaElement).value).toBe('{bad')
})
it('预检只展示规范副本；保存才接纳服务端契约，并保留兄弟字段', async () => {
  const w = mountView(); await flushPromises()
  const out = await add(w)
  const current = draft(w)
  current.nodes.at(-1).inputs = { summary: { ref: ['nodes', 'llm', 'outputs', 'response'] } }
  current.config = { kept: { value: 2 } }
  await w.get('[data-testid="workflow-json"]').setValue(JSON.stringify(current)); await flushPromises()
  const canonical = structuredClone(current)
  const field = { key: 'summary', type: 'str', required: true, default: null, description: '摘要' }
  canonical.nodes.at(-1).outputs = [field]; canonical.outputs = [field]; canonical.version = 2
  api.validateWorkflow.mockResolvedValue({ definition: canonical, catalog: { sys: [], input: [], config: [], state: [], nodes: {} }, warnings: [] })
  await w.get('[data-testid="preflight-button"]').trigger('click'); await flushPromises()
  expect(draft(w).nodes.at(-1).outputs).toEqual([])
  expect(draft(w).outputs).toEqual([])
  api.saveWorkflow.mockResolvedValue(canonical)
  await w.get('[data-testid="save-button"]').trigger('click'); await flushPromises()
  expect(draft(w).nodes.at(-1)).toEqual(canonical.nodes.at(-1))
  expect(draft(w).config).toEqual(current.config)
  expect(draft(w).ui_layout.nodes[out.key]).toEqual({ x: 440, y: 120 })
})
it('节点绑定错误定位到output，流契约错误保留工作流定位', async () => {
  const w = mountView(); await flushPromises()
  const out = await add(w)
  api.validateWorkflow.mockRejectedValue({ response: { status: 422, data: { data: { metadata: { issues: [
    { field: 'nodes/1/inputs/summary', code: 'OUTPUT_BINDING_INVALID', message: '绑定来源缺失' },
    { field: 'outputs/0', code: 'OUTPUT_SCHEMA_CONFLICT', message: '流契约冲突' },
  ] } } } } })
  await w.get('[data-testid="preflight-button"]').trigger('click'); await flushPromises()
  expect(w.get('[data-testid="field-errors"]').text()).toContain('流契约冲突')
  w.getComponent(WorkflowCanvas).vm.$emit('select-node', out.key); await flushPromises()
  expect(w.get('[data-testid="node-issues"]').text()).toContain('绑定来源缺失')
  expect(draft(w).nodes.at(-1).key).toBe(out.key)
})
it('批量删除正式output仍保留flow声明及下游失效引用', async () => {
  const w = mountView(); await flushPromises()
  const out = await add(w)
  const current = draft(w)
  current.outputs = [{ key: 'summary', type: 'str', required: true, description: '' }]
  current.nodes[0].inputs.user_prompt = { ref: ['nodes', out.key, 'outputs', 'summary'] }
  current.edges = [{ source: out.key, target: 'END', condition: null, label: null }]
  await w.get('[data-testid="workflow-json"]').setValue(JSON.stringify(current)); await flushPromises()
  w.getComponent(WorkflowCanvas).vm.$emit('delete-nodes', [out.key]); await flushPromises()
  expect(draft(w).nodes).toHaveLength(1)
  expect(draft(w).edges).toEqual([])
  expect(draft(w).outputs).toEqual(current.outputs)
  expect(draft(w).nodes[0].inputs.user_prompt).toEqual(current.nodes[0].inputs.user_prompt)
  expect(draft(w).ui_layout.nodes[out.key]).toBeUndefined()
})
it('无END边也显示正式output的结束连线目标，改名立即同步画布', async () => {
  const w = mountView(); await flushPromises()
  const out = await add(w)
  expect((w.getComponent(WorkflowCanvas).props('nodes') as { id: string }[]).some(node => node.id === 'END')).toBe(true)
  w.getComponent(WorkflowCanvas).vm.$emit('select-node', out.key); await flushPromises()
  await w.get('[data-testid="node-name"]').setValue('正式结果'); await flushPromises()
  const node = (w.getComponent(WorkflowCanvas).props('nodes') as { id: string; data: { node: { name: string } } }[]).find(node => node.id === out.key)
  expect(node?.data.node.name).toBe('正式结果')
})

it('复制选区包含正式output UUID和绑定，排除输入伪节点与END', async () => {
  const w = mountView(); await flushPromises()
  const out = await add(w)
  const current = draft(w)
  current.nodes.at(-1).inputs = { summary: { ref: ['nodes', 'llm', 'outputs', 'response'] } }
  await w.get('[data-testid="workflow-json"]').setValue(JSON.stringify(current)); await flushPromises()
  const selected = current.nodes.at(-1)
  api.exportWorkflowSnippet.mockResolvedValue({
    snippet: { format: 'workflow-snippet', snippet_version: 1, schema_version: '2', source: { workflow_id: 'formal', kind: 'task' }, nodes: [selected], edges: [], layout: { [out.key]: { x: 440, y: 120 } }, dependencies: [] },
    selected_node_keys: [out.key], expanded_node_keys: [out.key], omitted_edges: [], warnings: [], limits: {},
  })
  w.getComponent(WorkflowCanvas).vm.$emit('selection-change', [out.key, '__io_input__', 'END']); await flushPromises()
  await w.get('[data-testid="snippet-copy-button"]').trigger('click')
  await w.get('[data-testid="snippet-export"]').trigger('click'); await flushPromises()
  expect(api.exportWorkflowSnippet.mock.calls[0][2]).toEqual([out.key])
  expect(api.exportWorkflowSnippet.mock.calls[0][1].nodes.at(-1).inputs).toEqual(selected.inputs)
  expect(draft(w)).toEqual(current)
})
