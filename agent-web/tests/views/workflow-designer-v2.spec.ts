// @vitest-environment happy-dom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { Component } from 'vue'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'

const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn() }))
const route = vi.hoisted(() => ({ name: 'workflow-design', params: { workflowId: 'rich' } }))
vi.mock('@/api/workflow', () => api)
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ push: vi.fn(), replace: vi.fn() }), onBeforeRouteLeave: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: { confirm: vi.fn() } }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: { props: ['nodes', 'edges', 'readonly'], template: '<div data-testid="canvas"><span v-for="node in nodes" :key="node.id">{{node.id}}</span></div>' } }))

beforeEach(() => {
  vi.clearAllMocks()
  api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow))
  api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true })
  api.validateWorkflow.mockResolvedValue({ definition: cloneWorkflow(richWorkflow), catalog: {}, warnings: [] })
  api.saveWorkflow.mockResolvedValue({ ...cloneWorkflow(richWorkflow), version: 8 })
})

describe('active v2 designer', () => {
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
})
