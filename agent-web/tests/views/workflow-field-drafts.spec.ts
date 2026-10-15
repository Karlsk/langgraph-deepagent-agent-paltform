// @vitest-environment happy-dom
import descriptorsFixture from '../fixtures/node-descriptors.json'
import { beforeEach, describe, expect, it, vi } from 'vitest'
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

describe('page-owned field drafts', () => {
  it('retains two fields and nodes, blocks save/copy with paths, and discards only the selected node', async () => {
    const doc = cloneWorkflow(richWorkflow)
    doc.nodes = ['fetch', 'other'].map(key => ({ key, name: key, type: 'http', config: { timeout: 30, max_retries: 0 }, inputs: { url: 'https://example.test' }, outputs: [], is_answer: false }))
    doc.edges = [{ source: 'fetch', target: 'other', condition: null, label: null }, { source: 'other', target: 'END', condition: null, label: null }]
    api.getWorkflow.mockResolvedValue(doc)
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    const canvas = wrapper.findComponent(WorkflowCanvas)
    canvas.vm.$emit('selection-change', ['fetch'])
    canvas.vm.$emit('select-node', 'fetch')
    await flushPromises()
    await wrapper.get('[data-testid="config-timeout"]').setValue('-')
    await wrapper.get('[data-testid="config-max_retries"]').setValue('oops')
    await wrapper.get('[data-testid="config-timeout"]').setValue('0.5')
    expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="draft-blockers"]').text()).toContain('fetch/config/max_retries')
    await wrapper.get('[data-testid="keep-node-draft"]').trigger('click')
    await flushPromises()
    canvas.vm.$emit('select-node', 'other')
    await flushPromises()
    await wrapper.get('[data-testid="config-timeout"]').setValue('-')
    expect(wrapper.get('[data-testid="draft-blockers"]').text()).toContain('other/config/timeout')
    expect(wrapper.get('[data-testid="snippet-copy-button"]').attributes('disabled')).toBeDefined()
    await wrapper.get('[data-testid="keep-node-draft"]').trigger('click')
    await flushPromises()
    canvas.vm.$emit('select-node', 'fetch')
    await flushPromises()
    expect((wrapper.get('[data-testid="config-max_retries"]').element as HTMLInputElement).value).toBe('oops')
    confirm.mockResolvedValueOnce('confirm')
    await wrapper.get('[data-testid="discard-node-draft"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="draft-blockers"]').text()).not.toContain('fetch/config/max_retries')
    expect(wrapper.get('[data-testid="draft-blockers"]').text()).toContain('other/config/timeout')
    expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
    expect(api.saveWorkflow).not.toHaveBeenCalled()
    canvas.vm.$emit('select-node', 'other')
    await flushPromises()
    expect((wrapper.get('[data-testid="config-timeout"]').element as HTMLInputElement).value).toBe('-')
    await wrapper.get('[data-testid="config-timeout"]').setValue('5')
    expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeUndefined()
    wrapper.unmount()
  })
  it('clears a discarded field raw-input blocker without requiring node unmount', async () => {
    const doc = cloneWorkflow(richWorkflow)
    doc.nodes[0] = { ...doc.nodes[0], type: 'http', inputs: { url: 'https://example.test' }, config: { timeout: 10 }, outputs: [] }
    api.getWorkflow.mockResolvedValue(doc)
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    const canvas = wrapper.findComponent(WorkflowCanvas)
    canvas.vm.$emit('selection-change', ['fetch'])
    canvas.vm.$emit('select-node', 'fetch')
    await flushPromises()
    const input = wrapper.get('[data-testid="config-timeout"]')
    ;(input.element as HTMLInputElement).value = '-'
    await input.trigger('input')
    expect(wrapper.get('[data-testid="snippet-copy-button"]').attributes('disabled')).toBeDefined()
    await wrapper.get('[data-testid="discard-config-timeout"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeUndefined()
    expect(wrapper.get('[data-testid="snippet-copy-button"]').attributes('disabled')).toBeUndefined()
    wrapper.unmount()
  })

  it('retains a schema default draft together with a binding draft when keeping the node open later', async () => {
    const doc = cloneWorkflow(richWorkflow)
    doc.nodes[0] = { ...doc.nodes[0], type: 'llm', inputs: {}, config: { output_mode: 'structured', business_schema: [{ key: 'answer', type: 'str', required: true, description: '' }] }, outputs: [] }
    api.getWorkflow.mockResolvedValue(doc)
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    const canvas = wrapper.findComponent(WorkflowCanvas)
    canvas.vm.$emit('select-node', 'fetch')
    await flushPromises()
    await wrapper.get('[data-testid="field-business-answer-default"]').setValue('{ schema unfinished')
    await wrapper.get('[data-testid="messages-mode"]').setValue('json')
    await wrapper.get('[data-testid="inputs-messages"]').setValue('[ unfinished')
    await wrapper.get('[data-testid="keep-node-draft"]').trigger('click')
    await flushPromises()
    canvas.vm.$emit('select-node', 'fetch')
    await flushPromises()
    expect((wrapper.get('[data-testid="field-business-answer-default"]').element as HTMLTextAreaElement).value).toBe('{ schema unfinished')
    await wrapper.get('[data-testid="inputs-messages"]').setValue('[]')
    expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
    await wrapper.get('[data-testid="field-business-answer-default"]').setValue('"done"')
    expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeUndefined()
    wrapper.unmount()
  })

})
