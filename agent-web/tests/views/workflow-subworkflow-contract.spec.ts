// @vitest-environment happy-dom
import descriptorsFixture from '../fixtures/node-descriptors.json'
import { beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { Component } from 'vue'
import { useRoute } from 'vue-router'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'

const api = vi.hoisted(() => ({ prepareNodeDebug: vi.fn(), executeNodeDebug: vi.fn(), listWorkflows: vi.fn().mockResolvedValue([]), listWorkflowVersions: vi.fn(), getWorkflowVersionContract: vi.fn(), getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn(), publishWorkflow: vi.fn(), streamTask: vi.fn() }))
const route = vi.hoisted(() => ({ name: 'workflow-design', params: { workflowId: 'rich' }, query: {} as Record<string, string> }))
const guard = vi.hoisted(() => ({ leave: null as null | (() => Promise<boolean>) }))
const confirm = vi.hoisted(() => vi.fn())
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

let latest = 2
function childContract(version: number) {
  return { workflow_id: 'child', version, schema_version: '2', kind: 'task', status: 'draft', body_hash: String(version).repeat(64), descriptor_revision: 'a'.repeat(64), inputs: [{ key: 'count', type: 'int', required: true, description: '' }, ...(version >= 3 ? [{ key: 'fresh', type: 'str', required: true, description: '' }] : []), ...(version >= 4 ? [{ key: 'tag', type: 'bool', required: true, description: '' }] : [])], outputs: [{ key: 'result', type: 'str', required: true, description: '' }] }
}
it('keeps automatic pins provisional, refreshes after failed PUT, and installs only the successful saved pin', async () => {
  latest = 2
  const doc = cloneWorkflow(richWorkflow)
  doc.nodes[0] = { ...doc.nodes[0], type: 'subworkflow', config: { workflow_id: 'child', version: null, inputs_mapping: { count: 0 }, timeout: 600 }, inputs: {}, outputs: [] }
  api.getWorkflow.mockResolvedValue(doc)
  api.listWorkflows.mockResolvedValue([{ workflow_id: 'child', kind: 'task' }])
  api.listWorkflowVersions.mockImplementation(async (_id, _page, size) => ({ items: (size === 1 ? [latest] : [latest, 1]).map(version => ({ version, kind: 'task', status: 'draft' })), total: 2 }))
  api.getWorkflowVersionContract.mockImplementation(async (_id, version) => childContract(version))
  api.validateWorkflow.mockImplementation(async request => {
    latest = Math.max(latest, 3)
    const definition = cloneWorkflow(request.definition)
    definition.nodes[0].config.version = latest
    definition.nodes[0].outputs = childContract(latest).outputs as never
    return { definition, catalog: { sys: [], input: [], config: [], state: [], nodes: {} }, warnings: [] }
  })
  api.saveWorkflow.mockImplementationOnce(async () => {
    latest = 4
    throw { response: { status: 422, data: { data: { metadata: { issues: [{ field: 'nodes/0/config/inputs_mapping/tag', code: 'MAPPING_MISSING_FIELD', message: 'tag is required' }] } } } } }
  }).mockImplementation(async (_id, definition) => {
    const saved = cloneWorkflow(definition)
    saved.version = 8
    saved.nodes[0].config.version = latest
    saved.nodes[0].outputs = childContract(latest).outputs as never
    return saved
  })
  const w = mount(WorkflowDesignerView as Component)
  const draft = () => JSON.parse((w.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
  await flushPromises()
  w.getComponent(WorkflowCanvas).vm.$emit('select-node', 'fetch')
  await flushPromises()
  expect(w.get('[data-testid="subworkflow-contract-source"]').text()).toContain('v2')
  await w.get('[data-testid="preflight-button"]').trigger('click')
  await flushPromises()
  expect(w.get('[data-testid="subworkflow-contract-source"]').text()).toContain('v3')
  expect(draft().nodes[0].config.version).toBeNull()
  await w.get('[data-testid="mapping-fresh"]').setValue('kept')
  await w.get('[data-testid="save-button"]').trigger('click')
  await flushPromises()
  expect(w.get('[data-testid="subworkflow-contract-source"]').text()).toContain('v4')
  expect(draft().nodes[0].config).toMatchObject({ version: null, inputs_mapping: { count: 0, fresh: 'kept' } })
  await w.get('[data-testid="mapping-tag"]').setValue(true)
  await w.get('[data-testid="mapping-tag"]').setValue(false)
  await w.get('[data-testid="save-button"]').trigger('click')
  await flushPromises()
  expect(draft().nodes[0].config).toMatchObject({ version: 4, inputs_mapping: { count: 0, fresh: 'kept', tag: false } })
  expect(draft().nodes[0].outputs).toEqual(childContract(4).outputs)
  expect(api.getWorkflowVersionContract).toHaveBeenLastCalledWith('child', 4)
  w.unmount()
})
