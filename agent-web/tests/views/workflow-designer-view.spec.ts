// @vitest-environment happy-dom
import descriptorsFixture from '../fixtures/node-descriptors.json'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { Component } from 'vue'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'

const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn() }))
const route = vi.hoisted(() => ({ name: 'workflow-design', params: { workflowId: 'rich' }, query: {} as Record<string, string> }))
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
  api.listNodeDescriptors.mockResolvedValue(structuredClone(descriptorsFixture))
  route.name = 'workflow-design'
  route.params = { workflowId: 'rich' }
  route.query = {}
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
    // 首位是 __io_input__ → entry_point 的虚线展示边（richWorkflow 的 entry_point 是 fetch）。
    expect(edges.map((edge) => edge.id)).toEqual(['v2-io-entry-edge', 'v2-edge-0', 'v2-edge-1', 'v2-edge-2'])
    expect(wrapper.find('[data-testid="workflow-json"]').element).toHaveProperty('value', expect.stringContaining('API_TOKEN'))
  })

  it('new mode starts a blank v2 document with an editable ID', async () => {
    route.name = 'workflow-new-design'
    route.params = {} as { workflowId: string }
    const wrapper = mountView()
    await flushPromises()
    expect(api.getWorkflow).not.toHaveBeenCalled()
    const nodes = canvas.props.nodes as Array<{ id: string; type: string }>
    // 空工作流没有终端节点，因此只有输入伪节点；输出节点由「添加节点」创建或按终端派生。
    expect(nodes.every(node => node.id === '__io_input__')).toBe(true)
    expect(nodes).toHaveLength(1)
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

  it('allows authenticated editing without a legacy role capability', async () => {
    api.getWorkflowCapabilities.mockResolvedValueOnce({ can_edit: false })
    const wrapper = mountView()
    await flushPromises()
    expect(canvas.props.readonly).toBe(false)
    expect(wrapper.find('[data-testid="save-button"]').exists()).toBe(true)
    expect(api.getWorkflowCapabilities).not.toHaveBeenCalled()
    const editor = wrapper.find('[data-testid="workflow-json"]')
    expect(editor.attributes('readonly')).toBeUndefined()
    await editor.setValue(JSON.stringify({ ...richWorkflow, description: 'shared local change' }))
    await wrapper.find('[data-testid="yaml-preview-button"]').trigger('click')
    expect(wrapper.find('[data-testid="workflow-preview"]').text()).toContain('"description": "shared local change"')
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

describe('WorkflowDesignerView Dify 顶栏', () => {
  it('编辑态：标题取定义名称、状态「已保存」、导航指向子页', async () => {
    const wrapper = mountView()
    await flushPromises()

    expect(wrapper.find('[data-testid="designer-title"]').text()).toBe('Rich')
    expect(wrapper.find('[data-testid="designer-save-state"]').text()).toBe('已保存')
    expect(wrapper.find('[data-testid="designer-save-state"]').classes()).not.toContain('is-dirty')
    expect(wrapper.find('[data-testid="designer-back"]').attributes('to')).toBe('/workflow')
    expect(wrapper.find('[data-testid="designer-nav-api"]').attributes('to')).toBe('/workflow/rich/api')
    expect(wrapper.find('[data-testid="designer-nav-logs"]').attributes('to')).toBe('/workflow/rich/logs')
    expect(wrapper.find('[data-testid="designer-nav-monitoring"]').attributes('to')).toBe('/workflow/rich/monitoring')
    expect(wrapper.text()).toContain('任务型')
  })

  it('编辑草稿后状态切为「有未保存修改」并标记 is-dirty', async () => {
    const wrapper = mountView()
    await flushPromises()

    await wrapper.find('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...richWorkflow, description: 'dirty' }))
    const state = wrapper.find('[data-testid="designer-save-state"]')
    expect(state.text()).toContain('未保存')
    expect(state.classes()).toContain('is-dirty')
  })

  it('新建态无 query：标题占位、状态「尚未创建」、隐藏子页导航', async () => {
    route.name = 'workflow-new-design'
    route.params = {} as { workflowId: string }
    const wrapper = mountView()
    await flushPromises()

    expect(wrapper.find('[data-testid="designer-title"]').text()).toBe('新建工作流')
    expect(wrapper.find('[data-testid="designer-save-state"]').text()).toBe('尚未创建')
    expect(wrapper.find('[data-testid="designer-nav-api"]').exists()).toBe(false)
    expect((wrapper.find('[data-testid="workflow-id-input"]').element as HTMLInputElement).value).toBe('')
  })

  it('新建态带 query：创建弹窗初值写入文档，ID 预填且仍可编辑', async () => {
    route.name = 'workflow-new-design'
    route.params = {} as { workflowId: string }
    route.query = { workflowId: 'wf_new_1a2b', kind: 'chat', name: '新流程', description: '来自弹窗' }
    const wrapper = mountView()
    await flushPromises()

    const idInput = wrapper.find('[data-testid="workflow-id-input"]')
    expect((idInput.element as HTMLInputElement).value).toBe('wf_new_1a2b')
    expect(idInput.attributes('disabled')).toBeUndefined()
    expect(wrapper.find('[data-testid="designer-title"]').text()).toBe('新流程')
    expect(wrapper.find('[data-testid="designer-save-state"]').text()).toBe('尚未创建')
    expect(wrapper.text()).toContain('对话型')
    expect(JSON.parse((wrapper.find('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)).toMatchObject({
      workflow_id: 'wf_new_1a2b', kind: 'chat', name: '新流程', description: '来自弹窗', status: 'draft',
    })
  })

  it('query 只给名称时仍按 task 型建空白文档，且不因初值判脏', async () => {
    route.name = 'workflow-new-design'
    route.params = {} as { workflowId: string }
    route.query = { name: '仅名称' }
    const wrapper = mountView()
    await flushPromises()

    const draft = JSON.parse((wrapper.find('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
    expect(draft).toMatchObject({ workflow_id: '', kind: 'task', name: '仅名称', description: '' })
    expect(wrapper.find('[data-testid="designer-title"]').text()).toBe('仅名称')
    expect(wrapper.find('[data-testid="designer-save-state"]').text()).toBe('尚未创建')
    expect(wrapper.find('[data-testid="save-button"]').attributes('disabled')).toBeUndefined()
  })

  it('query 为数组（重复参数）时忽略，保持无参新建行为', async () => {
    route.name = 'workflow-new-design'
    route.params = {} as { workflowId: string }
    route.query = { workflowId: ['a', 'b'], name: ['x'] } as unknown as Record<string, string>
    const wrapper = mountView()
    await flushPromises()

    expect(wrapper.find('[data-testid="designer-title"]').text()).toBe('新建工作流')
    expect((wrapper.find('[data-testid="workflow-id-input"]').element as HTMLInputElement).value).toBe('')
  })
})
