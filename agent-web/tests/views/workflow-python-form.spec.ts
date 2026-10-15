// @vitest-environment happy-dom
import { bindingField } from '../helpers/bindingEditor'
import descriptorsFixture from '../fixtures/node-descriptors.json'
import { beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { Component } from 'vue'
import { useRoute } from 'vue-router'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'

const api = vi.hoisted(() => ({ prepareNodeDebug: vi.fn(), executeNodeDebug: vi.fn(), listWorkflows: vi.fn().mockResolvedValue([]), listWorkflowVersions: vi.fn().mockResolvedValue({ items: [], total: 0 }), getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn(), publishWorkflow: vi.fn(), streamTask: vi.fn() }))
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
  api.validateWorkflow.mockResolvedValue({ definition: cloneWorkflow(richWorkflow), catalog: {}, warnings: [] })
  api.saveWorkflow.mockResolvedValue({ ...cloneWorkflow(richWorkflow), version: 8 })
})

it('edits Python code, parameter bindings and output fields then saves the current contract', async () => {
  const doc = cloneWorkflow(richWorkflow)
  doc.nodes[0] = { ...doc.nodes[0], type: 'python', inputs: { a: 1 }, config: { code: 'def main(a): return {"count": a}', sandboxed: false, future: { keep: true } }, outputs: [{ key: 'count', type: 'int', required: true, description: '' }] }
  api.getWorkflow.mockResolvedValue(doc)
  api.validateWorkflow.mockImplementation(async request => ({ definition: request.definition, catalog: {}, warnings: [] }))
  api.saveWorkflow.mockImplementation(async (_id, definition) => ({ ...definition, version: 8 }))
  const w = mount(WorkflowDesignerView as Component)
  await flushPromises()
  w.getComponent(WorkflowCanvas).vm.$emit('select-node', 'fetch')
  await flushPromises()
  await w.get('[data-testid="config-code"]').setValue('def main(a):\n    return {"count": a + 1}')
  await w.get('[data-testid="inputs-a"]').setValue('0')
  await w.get('[data-testid="field-python-output-count-type"]').setValue('float')
  await w.get('[data-testid="save-button"]').trigger('click')
  await flushPromises()
  expect(api.saveWorkflow).toHaveBeenCalledWith('rich', expect.objectContaining({ nodes: expect.arrayContaining([expect.objectContaining({ key: 'fetch', inputs: { a: 0 }, config: { code: 'def main(a):\n    return {"count": a + 1}', sandboxed: false, future: { keep: true } }, outputs: [expect.objectContaining({ key: 'count', type: 'float' })] })]) }))
  w.unmount()
})

it('restores an unsubmitted newly suggested parameter row after keeping and reopening the node', async () => {
  const doc = cloneWorkflow(richWorkflow)
  doc.nodes[0] = { ...doc.nodes[0], type: 'python', inputs: {}, config: { code: 'def main(count): return {"count": count}' }, outputs: [{ key: 'count', type: 'int', required: true, description: '' }] }
  api.getWorkflow.mockResolvedValue(doc)
  const w = mount(WorkflowDesignerView as Component)
  await flushPromises()
  const canvas = w.getComponent(WorkflowCanvas)
  canvas.vm.$emit('select-node', 'fetch')
  await flushPromises()
  await w.get('[data-testid="python-accept-parameters"]').trigger('click')
  await bindingField(w, 'inputs-count').get('[data-testid="fixed-type"]').setValue('int')
  await w.get('[data-testid="inputs-count"]').setValue('-')
  await w.get('[data-testid="keep-node-draft"]').trigger('click')
  await flushPromises()
  canvas.vm.$emit('select-node', 'fetch')
  await flushPromises()
  expect((w.get('[data-testid="inputs-count"]').element as HTMLInputElement).value).toBe('-')
  await w.get('[data-testid="inputs-count"]').setValue('0')
  const definition = JSON.parse((w.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
  expect(definition.nodes[0].inputs).toEqual({ count: 0 })
  expect(w.get('[data-testid="save-button"]').attributes('disabled')).toBeUndefined()
  w.unmount()
})
