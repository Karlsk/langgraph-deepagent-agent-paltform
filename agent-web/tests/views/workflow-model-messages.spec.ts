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

it('edits explicit message order, binds history and preserves prompts and memory choices through save', async () => {
  const doc = cloneWorkflow(richWorkflow)
  doc.kind = 'chat'
  doc.nodes[0] = { ...doc.nodes[0], type: 'llm', config: { provider_ref: 'offline/model' }, inputs: { system_prompt: 'kept system', user_prompt: 'kept user', messages: [{ role: 'system', content: 'first' }, { role: 'user', content: 'second' }] }, outputs: [] }
  api.getWorkflow.mockResolvedValue(doc)
  api.validateWorkflow.mockImplementation(async request => ({ definition: request.definition, catalog: {}, warnings: [] }))
  api.saveWorkflow.mockImplementation(async (_id, definition) => ({ ...definition, version: 8 }))
  const w = mount(WorkflowDesignerView as Component)
  await flushPromises()
  w.getComponent(WorkflowCanvas).vm.$emit('select-node', 'fetch')
  await flushPromises()
  expect(w.get('[data-testid="messages-priority"]').text()).toContain('不会发送')
  await w.get('[data-testid="message-content-1"]').setValue('quoted "reply"\nline')
  await w.get('[data-testid="message-role-1"]').setValue('assistant')
  await w.get('[data-testid="message-up-1"]').trigger('click')
  let draft = JSON.parse((w.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
  expect(draft.nodes[0].inputs.messages).toEqual([{ role: 'assistant', content: 'quoted "reply"\nline' }, { role: 'system', content: 'first' }])
  await w.get('[data-testid="messages-use-history"]').trigger('click')
  draft = JSON.parse((w.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
  expect(draft.nodes[0].inputs).toEqual({ system_prompt: 'kept system', user_prompt: 'kept user', messages: { ref: ['sys', 'history'] } })
  expect(draft.features.memory).toEqual(doc.features.memory)
  await w.get('[data-testid="meta-memory-enabled"]').setValue(true)
  draft = JSON.parse((w.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
  expect(draft.nodes[0].inputs.messages).toEqual({ ref: ['sys', 'history'] })
  await w.get('[data-testid="messages-clear"]').trigger('click')
  await w.get('[data-testid="save-button"]').trigger('click')
  await flushPromises()
  expect(api.saveWorkflow).toHaveBeenCalledWith('rich', expect.objectContaining({ nodes: expect.arrayContaining([expect.objectContaining({ inputs: { system_prompt: 'kept system', user_prompt: 'kept user' } })]) }))
  w.unmount()
})
