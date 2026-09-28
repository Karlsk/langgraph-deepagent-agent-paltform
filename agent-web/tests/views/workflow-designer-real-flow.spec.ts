// @vitest-environment happy-dom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { VueFlow } from '@vue-flow/core'
import type { Component } from 'vue'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'

const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('vue-router', () => ({ useRoute: () => ({ name: 'workflow-design', params: { workflowId: 'rich' } }), useRouter: () => ({ replace: vi.fn() }), onBeforeRouteLeave: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: { confirm: vi.fn() } }))

beforeEach(() => {
  vi.clearAllMocks()
  api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow))
  api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true })
})

describe('designer with installed Vue Flow', () => {
  it('does not mark load dirty, then persists a real position-change event in ui_layout', async () => {
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    expect(wrapper.text()).not.toContain('未保存')
    const flow = wrapper.findComponent(VueFlow)
    expect(flow.exists()).toBe(true)
    flow.vm.$emit('nodesChange', [{ type: 'position', id: 'fetch', position: { x: 321, y: 123 }, dragging: false }])
    await flushPromises()
    expect(wrapper.text()).toContain('未保存')
    expect((wrapper.find('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).toContain('"x": 321')
    wrapper.unmount()
  })
})
