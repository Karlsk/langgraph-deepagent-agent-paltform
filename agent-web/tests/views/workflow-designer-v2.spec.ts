// @vitest-environment happy-dom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { Component } from 'vue'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'

const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn() }))
const route = vi.hoisted(() => ({ name: 'workflow-design', params: { workflowId: 'rich' } }))
const guard = vi.hoisted(() => ({ leave: null as null | (() => Promise<boolean>) }))
const confirm = vi.hoisted(() => vi.fn())
vi.mock('@/api/workflow', () => api)
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ push: vi.fn(), replace: vi.fn() }), onBeforeRouteLeave: (fn: () => Promise<boolean>) => { guard.leave = fn } }))
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: { confirm } }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: { props: ['nodes', 'edges', 'readonly'], emits: ['select-node'], template: '<div data-testid="canvas"><button data-testid="select-fetch" @click="$emit(\'select-node\', \'fetch\')">fetch</button><button data-testid="select-pane" @click="$emit(\'select-node\', null)">pane</button><span v-for="node in nodes" :key="node.id">{{node.id}}</span></div>' } }))

beforeEach(() => {
  vi.clearAllMocks()
  guard.leave = null
  api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow))
  api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true })
  api.validateWorkflow.mockResolvedValue({ definition: cloneWorkflow(richWorkflow), catalog: {}, warnings: [] })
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
    expect(api.validateWorkflow).toHaveBeenCalledWith(expect.objectContaining({
      config: { limit: 2 }, status: 'published', version: 7,
    }))
    expect(api.saveWorkflow).toHaveBeenCalledOnce()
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
    expect(api.validateWorkflow).toHaveBeenCalledWith(expect.objectContaining({ description: 'edited' }))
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
    expect(api.validateWorkflow).toHaveBeenCalledWith(expect.objectContaining({
      status: 'published', version: 7, description: 'edited',
    }))
  })

  it('renames a node key and rewrites a self-template in the same node JSON edit', async () => {
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    await wrapper.find('[data-testid="select-fetch"]').trigger('click')
    const renamed = { ...richWorkflow.nodes[0], key: 'fetch_new' }
    await wrapper.find('[data-testid="node-json"]').setValue(JSON.stringify(renamed))
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    const submitted = api.validateWorkflow.mock.calls[0][0]
    expect(submitted.entry_point).toBe('fetch_new')
    expect(submitted.nodes[0].inputs.nested[1]).toContain('${nodes.fetch_new.outputs.answer}')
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
    expect(guard.leave).not.toBeNull()
    confirm.mockRejectedValueOnce('cancel')
    expect(await guard.leave!()).toBe(false)
    expect(confirm).toHaveBeenCalledOnce()
    const unload = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(unload)
    expect(unload.defaultPrevented).toBe(true)
  })

  it('opens the specific edge JSON when a preview issue targets an edge', async () => {
    api.validateWorkflow.mockRejectedValueOnce({ response: { status: 422, data: { data: { metadata: { issues: [
      { field: 'edges/1/condition/right', code: 'REF_INVALID', message: 'bad ref' },
    ] } } } } })
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    await wrapper.find('[data-testid="field-errors"] button').trigger('click')
    expect(wrapper.find('[data-testid="edge-json"]').text()).toContain('"label": "no"')
  })
})
