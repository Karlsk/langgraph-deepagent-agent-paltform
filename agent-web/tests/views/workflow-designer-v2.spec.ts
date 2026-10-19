// @vitest-environment happy-dom
import { advancedEditor, advancedValue } from '../helpers/bindingEditor'
import descriptorsFixture from '../fixtures/node-descriptors.json'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { config, flushPromises, mount } from '@vue/test-utils'
import type { Component } from 'vue'
import { useRoute } from 'vue-router'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import { debugDraft, deferred, preparedFixture, resultFixture } from '../fixtures/node-debug'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'

config.global.stubs['el-dialog'] = { props: ['modelValue'], template: '<section v-show="modelValue"><slot /><slot name="footer" /></section>' }

const api = vi.hoisted(() => ({ prepareNodeDebug: vi.fn(), executeNodeDebug: vi.fn(), listWorkflows: vi.fn().mockResolvedValue([]), listWorkflowVersions: vi.fn().mockResolvedValue({ items: [], total: 0 }), getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn(), publishWorkflow: vi.fn(), streamTask: vi.fn() }))
const route = vi.hoisted(() => ({ name: 'workflow-design', params: { workflowId: 'rich' }, query: {} as Record<string, string> }))
const guard = vi.hoisted(() => ({ leave: null as null | (() => Promise<boolean>) }))
const confirm = vi.hoisted(() => vi.fn())
const formalPreviews = () => api.validateWorkflow.mock.calls.filter(([request]) => !request.consumer)
vi.mock('@/api/workflow', () => api)
vi.mock('@/api/provider', () => ({ listProviders: vi.fn().mockResolvedValue([]), listAllProviderModels: vi.fn().mockResolvedValue([]) }))
vi.mock('vue-router', async () => { const { reactive } = await import('vue'); const activeRoute = reactive(route); return { useRoute: () => activeRoute, useRouter: () => ({ push: vi.fn(), replace: vi.fn() }), onBeforeRouteLeave: (fn: () => Promise<boolean>) => { guard.leave = fn }, onBeforeRouteUpdate: vi.fn() } })
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: { confirm } }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: { props: ['nodes', 'edges', 'readonly'], emits: ['select-node', 'select-edge', 'connect', 'update:edges'], template: '<div data-testid="canvas"><button data-testid="select-fetch" @click="$emit(\'select-node\', \'fetch\')">fetch</button><button data-testid="select-pane" @click="$emit(\'select-node\', null)">pane</button><span v-for="node in nodes" :key="node.id">{{node.id}}</span></div>' } }))

beforeEach(() => {
  vi.clearAllMocks()
  api.listNodeDescriptors.mockResolvedValue(structuredClone(descriptorsFixture))
  guard.leave = null
  Object.assign(useRoute(), { name: 'workflow-design', params: { workflowId: 'rich' }, query: {} })
  api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow))
  api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true })
  api.validateWorkflow.mockResolvedValue({ definition: cloneWorkflow(richWorkflow), catalog: { sys: [], input: [], config: [], state: [], nodes: {} }, warnings: [] })
  api.saveWorkflow.mockResolvedValue({ ...cloneWorkflow(richWorkflow), version: 8 })
})

describe('active v2 designer', () => {
  it('saves metadata panel edits through the v2 validation path', async () => {
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    await wrapper.find('[data-testid="meta-kind"]').setValue('task')
    await wrapper.find('[data-testid="meta-config"]').setValue('{"limit": 2}')
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(api.validateWorkflow).toHaveBeenCalledWith({ definition: expect.objectContaining({
      config: { limit: 2 }, status: 'published', version: 7,
    }) })
    expect(api.saveWorkflow).toHaveBeenCalledOnce()
  })

  it('retains invalid config draft while blocking save, selection and navigation', async () => {
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    await wrapper.get('[data-testid="properties-button"]').trigger('click'); await flushPromises()
    ;(wrapper.get('.workflow-meta details').element as HTMLDetailsElement).open = true
    await wrapper.find('[data-testid="meta-config"]').setValue('{bad')
    expect(wrapper.find('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
    await wrapper.find('[data-testid="select-fetch"]').trigger('click')
    expect(wrapper.find('[data-testid="meta-config"]').isVisible()).toBe(true)
    expect((wrapper.find('[data-testid="meta-config"]').element as HTMLTextAreaElement).value).toBe('{bad')
    const originalJson = (wrapper.find('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value
    await wrapper.find('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...richWorkflow, config: {} }))
    expect((wrapper.find('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).toBe(originalJson)
    expect((wrapper.find('[data-testid="meta-config"]').element as HTMLTextAreaElement).value).toBe('{bad')
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    expect(formalPreviews()).toHaveLength(0)
    expect(api.saveWorkflow).not.toHaveBeenCalled()
    confirm.mockRejectedValueOnce('cancel')
    expect(await guard.leave!()).toBe(false)
  })

  it('blocks invalid max_cycles and nested field default drafts', async () => {
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    await wrapper.find('[data-testid="meta-max-cycles"]').setValue('0')
    expect(wrapper.find('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
    await wrapper.find('[data-testid="meta-max-cycles"]').setValue('12')
    await wrapper.find('[data-testid="field-query-text-default"]').setValue('{bad')
    expect(wrapper.find('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
    await wrapper.find('[data-testid="select-fetch"]').trigger('click')
    expect((wrapper.find('[data-testid="field-query-text-default"]').element as HTMLTextAreaElement).value).toBe('{bad')
  })

  it('keeps a renamed nested invalid default blocking save until corrected', async () => {
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    await wrapper.find('[data-testid="field-query-text-default"]').setValue('{bad')
    await wrapper.find('[data-testid="field-query-key"]').setValue('request')
    await wrapper.find('[data-testid="field-request-text-key"]').setValue('body')
    expect((wrapper.find('[data-testid="field-request-body-default"]').element as HTMLTextAreaElement).value).toBe('{bad')
    expect(wrapper.find('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
    await wrapper.find('[data-testid="field-request-body-default"]').setValue('"ok"')
    expect(wrapper.find('[data-testid="save-button"]').attributes('disabled')).toBeUndefined()
  })

  it('shows malformed secret data and backend DSL shape issue without crashing or PUT', async () => {
    api.validateWorkflow.mockRejectedValueOnce({ response: { status: 422, data: { data: { metadata: { issues: [
      { field: 'secrets/token', code: 'DSL_SHAPE_INVALID', message: 'invalid secret ref' },
    ] } } } } })
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    await wrapper.find('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...richWorkflow, secrets: { token: null } }))
    expect(wrapper.find('[data-testid="workflow-meta-v2"]').exists()).toBe(true)
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="field-errors"]').text()).toContain('invalid secret ref')
    expect(api.saveWorkflow).not.toHaveBeenCalled()
  })

  it('rejects plaintext and extra secret keys at preview without PUT', async () => {
    api.validateWorkflow.mockRejectedValueOnce({ response: { status: 422, data: { data: { metadata: { issues: [
      { field: 'secrets/token', code: 'DSL_SHAPE_INVALID', message: 'invalid secret ref' },
    ] } } } } })
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    await wrapper.find('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...richWorkflow, secrets: { token: { env: 'API_TOKEN', value: 'plain', extra: true } } }))
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="field-errors"]').text()).toContain('invalid secret ref')
    expect(api.saveWorkflow).not.toHaveBeenCalled()
  })

  it('shows a v2 graph and a JSON document editor, then previews before saving', async () => {
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    expect(wrapper.find('[data-testid="canvas"]').text()).toContain('fetch')
    const editor = wrapper.find('[data-testid="workflow-json"]')
    expect(editor.exists()).toBe(true)
    await editor.setValue(JSON.stringify({ ...richWorkflow, description: 'edited' }))
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(api.validateWorkflow).toHaveBeenCalledWith({ definition: expect.objectContaining({ description: 'edited' }) })
    expect(api.saveWorkflow).toHaveBeenCalledWith('rich', expect.objectContaining({ description: 'edited' }))
    expect(wrapper.text()).toContain('8')
  })

  it('blocks an old DSL definition and never offers an unsafe save', async () => {
    api.getWorkflow.mockResolvedValue({ workflow_id: 'rich', state_schema: {}, nodes: [], edges: [] })
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    expect(wrapper.find('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('[data-testid="field-errors"]').text()).toMatch(/v2|解析/)
  })

  it('keeps status and version server controlled when editing the JSON document', async () => {
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    await wrapper.find('[data-testid="workflow-json"]').setValue(JSON.stringify({
      ...richWorkflow, status: 'draft', version: 999, description: 'edited',
    }))
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(api.validateWorkflow).toHaveBeenCalledWith({ definition: expect.objectContaining({
      status: 'published', version: 7, description: 'edited',
    }) })
  })

  it('rejects node JSON edits that change the immutable key', async () => {
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    await wrapper.find('[data-testid="select-fetch"]').trigger('click')
    const hijacked = { ...richWorkflow.nodes[0], key: 'fetch_new' }
    await wrapper.find('[data-testid="node-json"]').setValue(JSON.stringify(hijacked))
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(formalPreviews()).toHaveLength(0)
    expect(wrapper.text()).toContain('不可修改')
    expect(wrapper.find('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
    await wrapper.find('[data-testid="node-json"]').setValue(JSON.stringify(richWorkflow.nodes[0]))
    expect(wrapper.find('[data-testid="save-button"]').attributes('disabled')).toBeUndefined()
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    const submitted = formalPreviews()[0][0].definition
    expect(submitted.nodes[0].key).toBe('fetch')
    expect(submitted.entry_point).toBe('fetch')
  })

  it('keeps invalid node text on attempted selection and prompts before leaving', async () => {
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    await wrapper.find('[data-testid="select-fetch"]').trigger('click')
    await wrapper.find('[data-testid="node-json"]').setValue('{ unfinished')
    await wrapper.find('[data-testid="select-pane"]').trigger('click')
    expect(wrapper.find('[data-testid="node-json"]').exists()).toBe(true)
    expect((wrapper.find('[data-testid="node-json"]').element as HTMLTextAreaElement).value).toBe('{ unfinished')
    expect(wrapper.text()).toContain('未保存')
    expect(wrapper.find('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('[data-testid="publish-workflow"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('[data-testid="open-task"]').attributes('disabled')).toBeDefined()
    await wrapper.find('[data-testid="publish-workflow"]').trigger('click')
    await wrapper.find('[data-testid="open-task"]').trigger('click')
    await flushPromises()
    expect(api.publishWorkflow).not.toHaveBeenCalled()
    expect(api.streamTask).not.toHaveBeenCalled()
    expect((wrapper.find('[data-testid="node-json"]').element as HTMLTextAreaElement).value).toBe('{ unfinished')
    expect(guard.leave).not.toBeNull()
    confirm.mockRejectedValueOnce('cancel')
    expect(await guard.leave!()).toBe(false)
    expect(confirm).toHaveBeenCalledOnce()
    const unload = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(unload)
    expect(unload.defaultPrevented).toBe(true)
  })

  it('opens the specific edge editor when a preview issue targets an edge', async () => {
    api.validateWorkflow.mockRejectedValueOnce({ response: { status: 422, data: { data: { metadata: { issues: [
      { field: 'edges/1/condition/right', code: 'REF_INVALID', message: 'bad ref' },
    ] } } } } })
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    await wrapper.find('[data-testid="field-errors"] button').trigger('click')
    await flushPromises()
    expect((wrapper.get('[data-testid="edge-label"]').element as HTMLInputElement).value).toBe('no')
  })
})

it('wires the selected v2 node panel, explicit preview, draft invalidation and full JSON preservation', async () => {
  api.validateWorkflow.mockResolvedValue({ definition: cloneWorkflow(richWorkflow), catalog: { sys: [], input: [], config: [], state: [], nodes: {} }, warnings: [] })
  const wrapper = mount(WorkflowDesignerView as Component)
  await flushPromises()
  await wrapper.get('[data-testid="select-fetch"]').trigger('click')
  await wrapper.get('[data-testid="node-name"]').setValue('Display only')
  await wrapper.get('[data-testid="preflight-button"]').trigger('click')
  await flushPromises()
  expect(api.saveWorkflow).not.toHaveBeenCalled()
  expect(wrapper.get('[data-testid="catalog-status"]').text()).toContain('权威')
  await wrapper.get('[data-testid="node-json"]').setValue('{unfinished')
  expect(wrapper.get('[data-testid="catalog-status"]').text()).toContain('暂定')
  await wrapper.get('[data-testid="node-json"]').setValue(JSON.stringify({ ...richWorkflow.nodes[0], name: 'Display only' }))
  await wrapper.get('[data-testid="save-button"]').trigger('click')
  await flushPromises()
  expect(api.saveWorkflow).toHaveBeenCalledWith('rich', expect.objectContaining({ secrets: richWorkflow.secrets, nodes: expect.arrayContaining([expect.objectContaining({ key: 'fetch', name: 'Display only', config: richWorkflow.nodes[0].config })]) }))
})
it('retains an invalid input draft through other edits and blocks JSON replacement and leaving', async () => {
  const http = { ...cloneWorkflow(richWorkflow), nodes: [{ key: 'fetch', name: 'Fetch', type: 'http', inputs: { url: 'https://example.test' }, config: { timeout: 30 }, outputs: [], is_answer: false }] }
  api.getWorkflow.mockResolvedValueOnce(http)
  const wrapper = mount(WorkflowDesignerView as Component)
  await flushPromises()
  await wrapper.get('[data-testid="select-fetch"]').trigger('click')
  await advancedValue(wrapper, 'inputs-body', '{broken')
  await wrapper.get('[data-testid="node-name"]').setValue('Name edit')
  // key 是系统生成的稳定标识：表单里只读展示
  expect(wrapper.get('[data-testid="node-key"]').attributes('readonly')).toBeDefined()
  await wrapper.get('[data-testid="node-json"]').setValue(JSON.stringify(http.nodes[0]))
  await wrapper.get('[data-testid="select-pane"]').trigger('click')
  expect((wrapper.get('[data-testid="inputs-body"]').element as HTMLTextAreaElement).value).toBe('{broken')
  expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
  confirm.mockRejectedValueOnce('cancel')
  expect(await guard.leave!()).toBe(false)
  await advancedValue(wrapper, 'inputs-body', '{"ref":["input", ""]}')
  expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeUndefined()
  await wrapper.get('[data-testid="save-button"]').trigger('click')
  await flushPromises()
  expect(api.validateWorkflow).toHaveBeenCalledWith({ definition: expect.objectContaining({ nodes: [expect.objectContaining({ name: 'Name edit', inputs: { url: 'https://example.test', body: { ref: ['input', ''] } } })] }) })
})
it('keeps malformed complete-node JSON as a local draft instead of crashing the form', async () => {
  const wrapper = mount(WorkflowDesignerView as Component)
  await flushPromises()
  await wrapper.get('[data-testid="select-fetch"]').trigger('click')
  await wrapper.get('[data-testid="node-json"]').setValue('{"key":"fetch","type":"http"}')
  expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
  expect((wrapper.get('[data-testid="node-json"]').element as HTMLTextAreaElement).value).toBe('{"key":"fetch","type":"http"}')
})

describe('Task 5 review: immutable node keys', () => {
  it('key input is read-only and JSON key changes are rejected with a clear issue', async () => {
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    await wrapper.get('[data-testid="select-fetch"]').trigger('click')
    const keyInput = wrapper.get('[data-testid="node-key"]')
    expect(keyInput.attributes('readonly')).toBeDefined()
    expect((keyInput.element as HTMLInputElement).value).toBe('fetch')
    expect(wrapper.find('[data-testid="node-key-error"]').exists()).toBe(false)
    await wrapper.get('[data-testid="node-json"]').setValue(JSON.stringify({ ...richWorkflow.nodes[0], key: 'loop_a' }))
    expect(wrapper.text()).toContain('不可修改')
    expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="preflight-button"]').attributes('disabled')).toBeDefined()
    await wrapper.get('[data-testid="node-json"]').setValue(JSON.stringify(richWorkflow.nodes[0]))
    expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeUndefined()
    await wrapper.get('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(api.validateWorkflow).toHaveBeenCalledWith({ definition: expect.objectContaining({ nodes: expect.arrayContaining([expect.objectContaining({ key: 'fetch' })]) }) })
    expect(JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).nodes[0].inputs).toEqual(richWorkflow.nodes[0].inputs)
  })
})

describe('Task 5 review: unsafe nested JSON shapes', () => {
  it.each([
    { name: 'node outputs null', target: 'node', patch: { outputs: [null] } },
    { name: 'node object fields object', target: 'node', patch: { outputs: [{ key: 'result', type: 'object', fields: {} }] } },
    { name: 'workflow inputs null', target: 'document', patch: { inputs: [null] } },
    { name: 'workflow outputs null', target: 'document', patch: { outputs: [null] } },
    { name: 'workflow object fields object', target: 'document', patch: { inputs: [{ key: 'request', type: 'object', fields: {} }] } },
    { name: 'nested fields null entry', target: 'document', patch: { inputs: [{ key: 'request', type: 'object', fields: [{ key: 'nested', type: 'object', fields: [null] }] }] } },
    { name: 'state null entry', target: 'document', patch: { state: { x: null } } },
  ])('retains $name as an editable invalid draft without rendering it', async ({ target, patch }) => {
    const renderError = vi.fn()
    const wrapper = mount(WorkflowDesignerView as Component, { global: { config: { errorHandler: renderError } } })
    await flushPromises()
    if (target === 'node') await wrapper.get('[data-testid="select-fetch"]').trigger('click')
    const selector = target === 'node' ? '[data-testid="node-json"]' : '[data-testid="workflow-json"]'
    const original = target === 'node' ? richWorkflow.nodes[0] : richWorkflow
    const raw = JSON.stringify({ ...original, ...patch })
    await wrapper.get(selector).setValue(raw)
    expect(renderError).not.toHaveBeenCalled()
    expect((wrapper.get(selector).element as HTMLTextAreaElement).value).toBe(raw)
    expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="field-errors"]').text()).toMatch(/JSON|结构|解析/)
    await wrapper.get('[data-testid="save-button"]').trigger('click')
    expect(formalPreviews()).toHaveLength(0)
    expect(api.saveWorkflow).not.toHaveBeenCalled()
    await wrapper.get(selector).setValue(JSON.stringify(original))
    expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeUndefined()
  })
})
it('also retains a null state declaration typed through the metadata JSON editor', async () => {
  const wrapper = mount(WorkflowDesignerView as Component)
  await flushPromises()
  await wrapper.get('[data-testid="meta-state"]').setValue('{"x":null}')
  expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
  await wrapper.get('[data-testid="select-fetch"]').trigger('click')
  expect((wrapper.get('[data-testid="meta-state"]').element as HTMLTextAreaElement).value).toBe('{"x":null}')
  expect(wrapper.text()).toContain('State 声明必须是 JSON 对象')
  await wrapper.get('[data-testid="meta-state"]').setValue('{"x":{"type":"json","default":null,"reducer":"last"}}')
  expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeUndefined()
})

it('adds all six types and connects duplicate edges through the active designer', async () => {
  const wrapper = mount(WorkflowDesignerView as Component)
  await flushPromises()
  const canvas = wrapper.getComponent(WorkflowCanvas)
  const addedIds: Record<string, string> = {}
  for (const type of ['llm', 'http', 'python', 'subworkflow', 'react', 'loop']) {
    canvas.vm.$emit('pane-context-menu', { clientX: 120, clientY: 80, flowPosition: { x: 320, y: 240 } })
    await flushPromises()
    await wrapper.get('[data-testid="ctx-item-add-node"]').trigger('click')
    await flushPromises()
    await wrapper.get(`[data-testid="node-picker-item-${type}"]`).trigger('click')
    await flushPromises()
    addedIds[type] = (canvas.props('nodes') as { id: string }[]).at(-1)!.id
  }
  canvas.vm.$emit('connect', { source: 'fetch', target: addedIds.python })
  canvas.vm.$emit('connect', { source: 'fetch', target: addedIds.python })
  await flushPromises()
  const allNodes = canvas.props('nodes') as { id: string; data: { node: { type: string; name: string } } }[]
  expect(allNodes.map(n => n.id)).toEqual(expect.arrayContaining(Object.values(addedIds)))
  const edges = canvas.props('edges') as { id: string; source: string; target: string }[]
  expect(edges.filter(e => e.source === 'fetch' && e.target === addedIds.python)).toHaveLength(2)
  expect(new Set(edges.map(e => e.id)).size).toBe(edges.length)
})
it('edits exactly one duplicate edge by UI id preserving sibling condition and order', async () => {
  const wrapper = mount(WorkflowDesignerView as Component, { global: { stubs: { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } } } })
  await flushPromises()
  wrapper.getComponent(WorkflowCanvas).vm.$emit('select-edge', 'v2-edge-1')
  await flushPromises()
  await wrapper.get('[data-testid="edge-label"]').setValue('new label')
  await wrapper.get('[data-testid="condition-op"]').setValue('truthy')
  await wrapper.get('[data-testid="edge-confirm"]').trigger('click')
  await wrapper.get('[data-testid="save-button"]').trigger('click')
  await flushPromises()
  expect(formalPreviews()[0][0].definition.edges).toEqual([richWorkflow.edges[0], { ...richWorkflow.edges[1], label: 'new label', condition: { ...richWorkflow.edges[1].condition, op: 'truthy', right: null } }, richWorkflow.edges[2]])
})
it('surfaces subworkflow mapping errors at the selected node', async () => {
  const definition = cloneWorkflow(richWorkflow)
  definition.nodes[0] = { ...definition.nodes[0], type: 'subworkflow', inputs: {}, config: { workflow_id: '', version: null, inputs_mapping: {}, timeout: 600 } }
  api.getWorkflow.mockResolvedValueOnce(definition)
  api.validateWorkflow.mockRejectedValueOnce({ response: { status: 422, data: { data: { metadata: { issues: [{ field: 'nodes/0/config/inputs_mapping/query', code: 'MAPPING_MISSING_FIELD', message: '缺必填 query' }, { field: 'nodes/0/config/inputs_mapping/extra', code: 'MAPPING_EXTRA_KEY', message: '多余 extra' }] } } } } })
  const wrapper = mount(WorkflowDesignerView as Component)
  await flushPromises()
  await wrapper.get('[data-testid="preflight-button"]').trigger('click')
  await flushPromises()
  await wrapper.findAll('.designer-field-errors__item')[0].trigger('click')
  expect(wrapper.get('[data-testid="node-issues"]').text()).toContain('MAPPING_MISSING_FIELD')
  expect(wrapper.get('[data-testid="node-issues"]').text()).toContain('MAPPING_EXTRA_KEY')
})
it.each(['LOOP_BODY_FANOUT', 'LOOP_NESTING_FORBIDDEN'])('preflight %s rejects save and retains explicit loop DSL for correction', async code => {
  api.validateWorkflow.mockRejectedValueOnce({ response: { status: 422, data: { data: { metadata: { issues: [{ field: 'nodes/1/config/body', code, message: '当前不支持此 body 拓扑' }] } } } } })
  const wrapper = mount(WorkflowDesignerView as Component)
  await flushPromises()
  await wrapper.get('[data-testid="save-button"]').trigger('click')
  await flushPromises()
  expect(api.saveWorkflow).not.toHaveBeenCalled()
  await wrapper.get('.designer-field-errors__item').trigger('click')
  expect(wrapper.get('[data-testid="node-issues"]').text()).toContain(code)
  expect(JSON.parse((wrapper.get('[data-testid="node-json"]').element as HTMLTextAreaElement).value).config.body).toEqual(['body_a'])
})
it('shows normalized child pin as an unsaved preview without changing the source config', async () => {
  const original = cloneWorkflow(richWorkflow)
  original.nodes[0] = { ...original.nodes[0], type: 'subworkflow', inputs: {}, config: { workflow_id: 'child', version: null, inputs_mapping: {}, timeout: 600 } }
  const preview = cloneWorkflow(original)
  preview.nodes[0].config.version = 8
  api.getWorkflow.mockResolvedValueOnce(original)
  api.validateWorkflow.mockResolvedValueOnce({ definition: preview, catalog: { sys: [], input: [], config: [], state: [], nodes: {} }, warnings: [{ code: 'SUBWORKFLOW_VERSION_PINNED' }] })
  const wrapper = mount(WorkflowDesignerView as Component)
  await flushPromises()
  await wrapper.get('[data-testid="preflight-button"]').trigger('click')
  await flushPromises()
  await wrapper.get('[data-testid="select-fetch"]').trigger('click')
  expect(wrapper.get('[data-testid="subworkflow-pin-preview"]').text()).toContain('child @ 8')
  expect(JSON.parse((wrapper.get('[data-testid="node-json"]').element as HTMLTextAreaElement).value).config.version).toBeNull()
})
it('does not save the old edge behind an open condition draft and warns before leaving', async () => {
  const wrapper = mount(WorkflowDesignerView as Component, { global: { stubs: { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } } } })
  await flushPromises()
  wrapper.getComponent(WorkflowCanvas).vm.$emit('select-edge', 'v2-edge-0')
  await flushPromises()
  await advancedValue(wrapper, 'condition-left', '{bad')
  expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
  await wrapper.get('[data-testid="save-button"]').trigger('click')
  expect(api.saveWorkflow).not.toHaveBeenCalled()
  confirm.mockRejectedValueOnce('cancel')
  expect(await guard.leave!()).toBe(false)
  await wrapper.get('[data-testid="edge-discard"]').trigger('click'); await flushPromises()
  expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeUndefined()
})
it.each([0, 1])('allows actual UI selection of overlapping edge %s and edits only that edge', async index => {
  const wrapper = mount(WorkflowDesignerView as Component, { global: { stubs: { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } } } })
  await flushPromises()
  const choices = wrapper.findAll('[data-testid^="edge-select-v2-edge-"]')
  expect(choices).toHaveLength(3)
  expect(choices[index].text()).toContain(index === 0 ? 'yes' : 'no')
  await choices[index].trigger('click')
  expect((wrapper.get('[data-testid="edge-label"]').element as HTMLInputElement).value).toBe(index === 0 ? 'yes' : 'no')
  await wrapper.get('[data-testid="edge-label"]').setValue('edited through list')
  await wrapper.get('[data-testid="edge-confirm"]').trigger('click')
  await wrapper.get('[data-testid="save-button"]').trigger('click')
  await flushPromises()
  expect(formalPreviews()[0][0].definition.edges).toEqual(richWorkflow.edges.map((edge, i) => i === index ? { ...edge, label: 'edited through list' } : edge))
})


describe('P6 temporary debug designer wiring', () => {
  async function openDebug(showDebug = true) {
    api.getWorkflow.mockResolvedValueOnce(debugDraft())
    api.prepareNodeDebug.mockResolvedValue(preparedFixture())
    const wrapper = mount(WorkflowDesignerView as Component, { global: { stubs: { ElForm: { template: '<div><slot /></div>' }, ElFormItem: { template: '<div><slot /></div>' }, ElSelect: { template: '<div><slot /></div>' }, ElOptionGroup: { template: '<div><slot /></div>' }, ElOption: true, ElInputNumber: true, ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } } } })
    await flushPromises()
    await wrapper.get('[data-testid="select-fetch"]').trigger('click')
    if (showDebug) await wrapper.get('[data-testid="open-node-debug"]').trigger('click')
    return wrapper
  }
  it('prepares unsaved draft with unrelated bad config, never PUT/preflight or overwrites canvas pins', async () => {
    const w = await openDebug()
    await w.get('[data-testid="node-name"]').setValue('unsaved name')
    await w.get('[data-testid="debug-prepare"]').trigger('click'); await flushPromises()
    expect(api.prepareNodeDebug).toHaveBeenCalledWith('rich', 'fetch', expect.objectContaining({ nodes: expect.arrayContaining([expect.objectContaining({ name: 'unsaved name' })]) }), expect.any(AbortSignal))
    await w.get('[data-testid="debug-binding-0"]').setValue('{"text":"sample"}')
    expect(w.find('[data-testid="debug-execute"]').exists()).toBe(true)
    expect(JSON.parse((w.get('[data-testid="node-json"]').element as HTMLTextAreaElement).value).config.sandboxed).toBeUndefined()
    expect(api.saveWorkflow).not.toHaveBeenCalled(); expect(formalPreviews()).toHaveLength(0)
    w.unmount()
  })
  it.each(['ready', 'running', 'finished'])('preserves %s debug state across unrelated publishing-comment input/change', async phase => {
    const w = await openDebug()
    await w.get('[data-testid="debug-prepare"]').trigger('click'); await flushPromises()
    await w.get('[data-testid="debug-binding-0"]').setValue('{"text":"keep sample"}')
    const pending = deferred<ReturnType<typeof resultFixture>>()
    if (phase !== 'ready') {
      api.executeNodeDebug.mockReturnValueOnce(pending.promise)
      await w.get('[data-testid="debug-execute"]').trigger('click')
      if (phase === 'finished') { pending.resolve(resultFixture()); await flushPromises() }
    }
    const signal = (phase === 'ready' ? api.prepareNodeDebug.mock.calls.at(-1)![3] : api.executeNodeDebug.mock.calls.at(-1)![4]) as AbortSignal
    const comment = w.get('[data-testid="publish-comment"]')
    ;(comment.element as HTMLInputElement).value = 'release notes'
    comment.element.dispatchEvent(new Event('input', { bubbles: true }))
    expect(signal.aborted).toBe(false)
    comment.element.dispatchEvent(new Event('change', { bubbles: true }))
    expect(signal.aborted).toBe(false)
    await flushPromises()
    expect((w.get('[data-testid="debug-binding-0"]').element as HTMLTextAreaElement).value).toBe('{"text":"keep sample"}')
    expect(w.find('[data-testid="debug-execute"]').exists()).toBe(true)
    if (phase === 'running') { pending.resolve(resultFixture()); await flushPromises() }
    if (phase !== 'ready') expect(w.get('[data-testid="debug-result"]').text()).toContain('42')
    expect(api.prepareNodeDebug).toHaveBeenCalledTimes(1)
    expect(api.executeNodeDebug).toHaveBeenCalledTimes(phase === 'ready' ? 0 : 1)
    expect(api.saveWorkflow).not.toHaveBeenCalled()
    w.unmount()
  })
  it('key input stays readonly while unsaved name edits flow into debug prepare and save', async () => {
    const w = await openDebug()
    await w.get('[data-testid="node-name"]').setValue('legitimate unsaved name')
    const keyInput = w.get('[data-testid="node-key"]')
    expect(keyInput.attributes('readonly')).toBeDefined()
    expect((keyInput.element as HTMLInputElement).value).toBe('fetch')
    w.getComponent(WorkflowCanvas).vm.$emit('select-node', null)
    await flushPromises()
    expect(w.get('[data-testid="inspector-node"]').attributes('style')).toContain('display: none'); expect(w.get('[data-testid="inspector-node"]').attributes('inert')).toBeDefined()
    expect(w.get('[data-testid="save-button"]').attributes('disabled')).toBeUndefined()
    expect(w.get('[data-testid="preflight-button"]').attributes('disabled')).toBeUndefined()
    await w.get('[data-testid="select-fetch"]').trigger('click')
    await w.get('[data-testid="open-node-debug"]').trigger('click')
    expect(w.get('[data-testid="debug-prepare"]').attributes('disabled')).toBeUndefined()
    await w.get('[data-testid="debug-prepare"]').trigger('click'); await flushPromises()
    expect(api.prepareNodeDebug).toHaveBeenCalledWith('rich', 'fetch', expect.objectContaining({ nodes: expect.arrayContaining([expect.objectContaining({ key: 'fetch', name: 'legitimate unsaved name' })]) }), expect.any(AbortSignal))
    await w.get('[data-testid="save-button"]').trigger('click'); await flushPromises()
    expect(api.saveWorkflow).toHaveBeenCalledWith('rich', expect.objectContaining({ nodes: expect.arrayContaining([expect.objectContaining({ key: 'fetch', name: 'legitimate unsaved name' })]) }))
    w.unmount()
  })
  // node-key 只读，不再有 key 的 staged 输入场景
  it.each(['node-json', 'node-name', 'inputs-payload'])('synchronously invalidates pending prepare on raw/staged %s input', async selector => {
    const w = await openDebug()
    if (selector === 'inputs-payload') await advancedEditor(w, selector)
    const pending = deferred<ReturnType<typeof preparedFixture>>()
    api.prepareNodeDebug.mockReturnValueOnce(pending.promise)
    await w.get('[data-testid="debug-prepare"]').trigger('click')
    const signal = api.prepareNodeDebug.mock.calls.at(-1)![3] as AbortSignal
    const input = w.get(`[data-testid="${selector}"]`)
    ;(input.element as HTMLInputElement).value = '{unfinished'
    input.element.dispatchEvent(new Event('input', { bubbles: true }))
    expect(signal.aborted).toBe(true)
    pending.resolve(preparedFixture()); await flushPromises()
    expect(w.find('[data-testid="debug-execute"]').exists()).toBe(false)
    w.unmount()
  })
  it('keeps node debug receipt when switching presentation to an edge, then aborts on unmount', async () => {
    const w = await openDebug(); const pending = deferred<ReturnType<typeof preparedFixture>>()
    api.prepareNodeDebug.mockReturnValueOnce(pending.promise)
    await w.get('[data-testid="debug-prepare"]').trigger('click')
    const signal = api.prepareNodeDebug.mock.calls.at(-1)![3] as AbortSignal
    w.getComponent(WorkflowCanvas).vm.$emit('select-edge', 'v2-edge-0'); await flushPromises()
    expect(signal.aborted).toBe(false)
    pending.resolve(preparedFixture()); await flushPromises(); expect(w.find('[data-testid="debug-execute"]').exists()).toBe(true)
    expect(w.get('[data-testid="inspector-node"]').attributes('style')).toContain('display: none'); expect(w.get('[data-testid="inspector-node"]').attributes('inert')).toBeDefined()
    w.unmount(); expect(signal.aborted).toBe(true)
  })
  it.each(['workflow', 'node', 'close', 'unmount', 'meta', 'document', 'edge'])('invalidates synchronously on %s transition before late delivery', async transition => {
    const w = await openDebug(); const pending = deferred<ReturnType<typeof preparedFixture>>()
    api.prepareNodeDebug.mockReturnValueOnce(pending.promise)
    await w.get('[data-testid="debug-prepare"]').trigger('click')
    const signal = api.prepareNodeDebug.mock.calls.at(-1)![3] as AbortSignal
    if (transition === 'workflow') Object.assign(useRoute(), { params: { workflowId: 'other' } })
    else if (transition === 'node') { w.getComponent(WorkflowCanvas).vm.$emit('select-node', 'body_a'); await flushPromises() }
    else if (transition === 'close') w.get('[data-testid="debug-close"]').element.dispatchEvent(new Event('click', { bubbles: true }))
    else if (transition === 'unmount') w.unmount()
    else if (transition === 'meta') {
      const input = w.get('[data-testid="meta-config"]'); (input.element as HTMLTextAreaElement).value = '{bad'
      input.element.dispatchEvent(new Event('input', { bubbles: true }))
    } else if (transition === 'document') {
      w.getComponent(WorkflowCanvas).vm.$emit('select-node', null)
      await flushPromises(); await w.get('[data-testid="workflow-json"]').setValue('{invalid')
    } else w.getComponent(WorkflowCanvas).vm.$emit('update:edges', [])
    expect(signal.aborted).toBe(true)
    pending.resolve(preparedFixture()); await flushPromises()
    if (transition !== 'unmount') { expect(w.find('[data-testid="debug-execute"]').exists()).toBe(false); w.unmount() }
  })
  it('keeps selected node, prepared snapshot and sample when clicking backend binding issue', async () => {
    const w = await openDebug()
    await w.get('[data-testid="debug-prepare"]').trigger('click'); await flushPromises()
    api.executeNodeDebug.mockRejectedValueOnce({ response: { status: 422, data: { data: { metadata: { issues: [{ field: 'bindings/0/value', code: 'DEBUG_INPUT_INVALID', message: '修正样例' }] } } } } })
    await w.get('[data-testid="debug-binding-0"]').setValue('{"text":"keep"}')
    await w.get('[data-testid="debug-execute"]').trigger('click'); await flushPromises()
    await w.get('[data-testid="debug-errors"] button').trigger('click')
    expect(w.find('[data-testid="node-json"]').exists()).toBe(true)
    expect(w.find('[data-testid="debug-execute"]').exists()).toBe(true)
    expect((w.get('[data-testid="debug-binding-0"]').element as HTMLTextAreaElement).value).toBe('{"text":"keep"}')
    w.unmount()
  })
  it('new workflow explains create-first and does not call prepare', async () => {
    Object.assign(useRoute(), { name: 'workflow-new-design' })
    const w = mount(WorkflowDesignerView as Component); await flushPromises()
    expect(w.text()).toContain('先创建')
    expect(api.prepareNodeDebug).not.toHaveBeenCalled()
    w.unmount(); Object.assign(useRoute(), { name: 'workflow-design' })
  })
})
