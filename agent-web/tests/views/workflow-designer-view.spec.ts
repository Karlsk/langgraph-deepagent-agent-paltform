// @vitest-environment happy-dom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { Component } from 'vue'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'

const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn() }))
const route = vi.hoisted(() => ({ name: 'workflow-design', params: { workflowId: 'rich' } }))
const canvas = vi.hoisted(() => ({ props: {} as Record<string, unknown> }))
vi.mock('@/api/workflow', () => api)
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ replace: vi.fn() }), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: { confirm: vi.fn() } }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: {
  props: ['nodes', 'edges', 'readonly'], emits: ['select-node', 'update:nodes', 'update:edges'],
  template: '<div class="canvas-stub"></div>',
  setup(props: Record<string, unknown>) { canvas.props = props },
} }))

beforeEach(() => {
  vi.clearAllMocks()
  route.name = 'workflow-design'
  route.params = { workflowId: 'rich' }
  api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow))
  api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true })
})

function mountView() { return mount(WorkflowDesignerView as Component) }

describe('WorkflowDesignerView v2 projection', () => {
  it('loads v2 node keys, duplicate edges and stored positions without dropping document fields', async () => {
    const wrapper = mountView()
    await flushPromises()
    const nodes = canvas.props.nodes as Array<{ id: string; position: { x: number; y: number } }>
    const edges = canvas.props.edges as Array<{ id: string }>
    expect(nodes.find((node) => node.id === 'fetch')?.position).toEqual({ x: 10, y: 20 })
    expect(edges.map((edge) => edge.id)).toEqual(['v2-edge-0', 'v2-edge-1', 'v2-edge-2'])
    expect(wrapper.find('[data-testid="workflow-json"]').element).toHaveProperty('value', expect.stringContaining('API_TOKEN'))
  })

  it('new mode starts a blank v2 document with an editable ID', async () => {
    route.name = 'workflow-new-design'
    route.params = {} as { workflowId: string }
    const wrapper = mountView()
    await flushPromises()
    expect(api.getWorkflow).not.toHaveBeenCalled()
    expect(canvas.props.nodes).toEqual([])
    expect(wrapper.find('[data-testid="workflow-id-input"]').attributes('disabled')).toBeUndefined()
    expect((wrapper.find('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).toContain('"schema_version": "2"')
  })

  it('new mode keeps the chosen entry point in the v2 document', async () => {
    route.name = 'workflow-new-design'
    route.params = {} as { workflowId: string }
    const wrapper = mountView()
    await flushPromises()
    await wrapper.find('[data-testid="workflow-id-input"]').setValue('new_flow')
    const draft = JSON.parse((wrapper.find('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
    draft.nodes = [richWorkflow.nodes[0]]
    await wrapper.find('[data-testid="workflow-json"]').setValue(JSON.stringify(draft))
    await wrapper.find('[data-testid="entry-point-select"]').setValue('fetch')
    expect(JSON.parse((wrapper.find('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).entry_point).toBe('fetch')
  })

  it('load rejection remains visible and disables unsafe save', async () => {
    api.getWorkflow.mockRejectedValueOnce(new Error('server unavailable'))
    const wrapper = mountView()
    await flushPromises()
    expect(wrapper.find('[data-testid="field-errors"]').text()).toMatch(/解析失败/)
    expect(wrapper.find('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
  })

  it('read-only capability prevents canvas edits and hides save', async () => {
    api.getWorkflowCapabilities.mockResolvedValueOnce({ can_edit: false })
    const wrapper = mountView()
    await flushPromises()
    expect(canvas.props.readonly).toBe(true)
    expect(wrapper.find('[data-testid="save-button"]').exists()).toBe(false)
    const editor = wrapper.find('[data-testid="workflow-json"]')
    expect(editor.attributes('readonly')).toBeDefined()
    await editor.setValue(JSON.stringify({ ...richWorkflow, description: 'forbidden local change' }))
    await wrapper.find('[data-testid="yaml-preview-button"]').trigger('click')
    expect(wrapper.find('[data-testid="workflow-preview"]').text()).toContain('"description": "description"')
  })

  it('preview shows the current local definition', async () => {
    const wrapper = mountView()
    await flushPromises()
    await wrapper.find('[data-testid="yaml-preview-button"]').trigger('click')
    expect(wrapper.find('[data-testid="workflow-preview"]').text()).toContain('"schema_version": "2"')
  })

  it('makes JSON and the canvas read-only throughout a pending PUT', async () => {
    let releasePut!: (value: unknown) => void
    api.validateWorkflow.mockResolvedValueOnce({ definition: richWorkflow, catalog: {}, warnings: [] })
    api.saveWorkflow.mockReturnValueOnce(new Promise((resolve) => { releasePut = resolve }))
    const wrapper = mountView()
    await flushPromises()
    const editor = wrapper.find('[data-testid="workflow-json"]')
    await editor.setValue(JSON.stringify({ ...richWorkflow, description: 'submitted' }))
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(canvas.props.readonly).toBe(true)
    expect(wrapper.find('[data-testid="workflow-json"]').attributes('readonly')).toBeDefined()
    expect(wrapper.find('[data-testid="entry-point-select"]').attributes('disabled')).toBeDefined()
    await wrapper.find('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...richWorkflow, description: 'later' }))
    releasePut({ ...cloneWorkflow(richWorkflow), description: 'submitted', version: 8 })
    await flushPromises()
    expect((wrapper.find('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).toContain('"description": "submitted"')
    expect(wrapper.text()).toContain('v8')
  })
})
