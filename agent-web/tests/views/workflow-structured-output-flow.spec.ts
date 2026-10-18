// @vitest-environment happy-dom
import { advancedValue } from '../helpers/bindingEditor'
import { beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import descriptors from '../fixtures/node-descriptors.json'
import { createBlankWorkflow } from '@/workflow/v2Model'
import { catalogEntries } from '@/workflow/v2Catalog'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('@/api/provider', () => ({ listProviders: vi.fn().mockResolvedValue([]), listAllProviderModels: vi.fn().mockResolvedValue([]) }))
vi.mock('element-plus', () => ({ ElMessage: Object.assign(vi.fn(), { warning: vi.fn() }), ElMessageBox: { confirm: vi.fn() } }))
vi.mock('vue-router', () => ({ useRoute: () => ({ name: 'workflow-design', params: { workflowId: 'flow' }, query: {} }), useRouter: () => ({ replace: vi.fn() }), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: { props: ['nodes', 'edges'], emits: ['select-node'], template: '<div />' } }))
const definition = () => {
  const d = createBlankWorkflow('flow', 'task')
  d.config = { kept: 'sibling' }
  d.entry_point = 'generate'
  d.nodes = [{ key: 'generate', type: 'llm', name: 'LLM', config: { provider_ref: 'offline/model', output_mode: 'structured', business_schema: [{ key: 'summary', type: 'str', required: true, description: '摘要' }] }, inputs: { user_prompt: 'generate' }, outputs: [], is_answer: false }, { key: 'out', type: 'output', name: '结果', inputs: {}, config: {}, outputs: [], is_answer: false }]
  d.edges = [{ source: 'generate', target: 'out', condition: null, label: null }, { source: 'out', target: 'END', condition: null, label: null }]
  return d
}
beforeEach(() => {
  vi.clearAllMocks()
  api.getWorkflow.mockResolvedValue(definition())
  api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true })
  api.listNodeDescriptors.mockResolvedValue(structuredClone(descriptors))
})
const mounted = () => mount(WorkflowDesignerView, { global: { stubs: { ElDialog: { template: '<div><slot/><slot name="footer"/></div>' }, ElSelect: true, ElOption: true, ElOptionGroup: true, ElInputNumber: true } } })
const draft = (w: ReturnType<typeof mounted>) => JSON.parse((w.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
it('structured result子字段进入变量目录，并被正式output改名绑定，保存往返保留schema', async () => {
  const w = mounted(); await flushPromises()
  expect(catalogEntries(definition(), null, descriptors as never).map(entry => entry.path.join('.'))).toContain('nodes.generate.outputs.result.summary')
  w.getComponent(WorkflowCanvas).vm.$emit('select-node', 'out'); await flushPromises()
  await w.get('[data-testid="inputs-new-key"]').setValue('report')
  await w.get('[data-testid="inputs-add"]').trigger('click')
  await advancedValue(w, 'inputs-report', JSON.stringify({ ref: ['nodes', 'generate', 'outputs', 'result', 'summary'] })); await flushPromises()
  const canonical = draft(w)
  expect(canonical.outputs[0]).toMatchObject({ key: 'report', type: 'str', required: true })
  canonical.version = 2
  api.validateWorkflow.mockResolvedValue({ definition: canonical, warnings: [], catalog: { sys: [], input: [], config: [], state: [], nodes: {} } })
  api.saveWorkflow.mockResolvedValue(canonical)
  await w.get('[data-testid="save-button"]').trigger('click'); await flushPromises()
  expect(draft(w).nodes[0].config.business_schema).toEqual(definition().nodes[0].config.business_schema)
  expect(draft(w).config).toEqual({ kept: 'sibling' })
  expect(draft(w).nodes[1].inputs.report.ref).toEqual(['nodes', 'generate', 'outputs', 'result', 'summary'])
})
it('显式模式切换同步生成契约，保留失效ref给后端定位', async () => {
  const d = definition()
  d.nodes[1].inputs = { report: { ref: ['nodes', 'generate', 'outputs', 'result', 'summary'] } }
  api.getWorkflow.mockResolvedValue(d)
  const w = mounted(); await flushPromises()
  w.getComponent(WorkflowCanvas).vm.$emit('select-node', 'generate'); await flushPromises()
  await w.get('[data-testid="llm-output-mode"]').setValue('text'); await flushPromises()
  expect(draft(w).nodes[0].outputs[0].key).toBe('response')
  expect(draft(w).nodes[1].inputs).toEqual(d.nodes[1].inputs)
  api.validateWorkflow.mockRejectedValue({ response: { status: 422, data: { data: { metadata: { issues: [{ field: 'nodes/1/inputs/report', code: 'REF_NOT_FOUND', message: '来源字段已不存在' }] } } } } })
  await w.get('[data-testid="preflight-button"]').trigger('click'); await flushPromises()
  expect(w.get('[data-testid="field-errors"]').text()).toContain('来源字段已不存在')
})
it('当前FieldDef缺省来自描述，最小业务字段和子流对象保留可引用类型', async () => {
  const d = definition()
  d.nodes[0].config.business_schema = [{ key: 'summary' }] as never
  expect(catalogEntries(d, null, descriptors as never).find(entry => entry.path.join('.') === 'nodes.generate.outputs.result.summary')?.type).toBe('str')
  api.getWorkflow.mockResolvedValue(d)
  const w = mounted(); await flushPromises()
  w.getComponent(WorkflowCanvas).vm.$emit('select-node', 'generate'); await flushPromises()
  expect((w.get('[data-testid="field-business-summary-required"]').element as HTMLInputElement).checked).toBe(true)
})

it('独立返回结果入口允许主动删除最后绑定移除后保留的声明并保存', async () => {
  const d = definition()
  d.outputs = [{ key: 'report', type: 'str', required: true, description: '' }]
  api.getWorkflow.mockResolvedValue(d)
  const w = mounted(); await flushPromises()
  await w.get('[data-testid="results-button"]').trigger('click'); await flushPromises()
  expect(w.get('[data-testid="io-schema-title"]').text()).toBe('返回结果契约')
  const remove = w.get('[data-testid="io-schema-panel"]').findAll('button').find(button => button.text() === '删除字段')!
  await remove.trigger('click'); await flushPromises()
  expect(draft(w).outputs).toEqual([])
  const canonical = draft(w)
  api.validateWorkflow.mockResolvedValue({ definition: canonical, warnings: [], catalog: {} })
  api.saveWorkflow.mockResolvedValue(canonical)
  await w.get('[data-testid="workspace-right"] [data-close]').trigger('click'); await flushPromises()
  await w.get('[data-testid="save-button"]').trigger('click'); await flushPromises()
  expect(api.saveWorkflow.mock.calls[0][1].outputs).toEqual([])
})

it('chat的独立返回结果入口展示Answer与流式诊断', async () => {
  const d = definition(); d.kind = 'chat'; d.nodes[0].config = { output_mode: 'text' }; d.nodes[0].is_answer = true
  api.getWorkflow.mockResolvedValue(d)
  const w = mounted(); await flushPromises()
  await w.get('[data-testid="results-button"]').trigger('click'); await flushPromises()
  expect(w.find('[data-testid="chat-answer-outlet"]').exists()).toBe(true)
  expect(w.get('[data-testid="chat-answer-providers"]').text()).toContain('LLM')
})
