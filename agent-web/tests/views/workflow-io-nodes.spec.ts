// @vitest-environment happy-dom
import descriptorsFixture from '../fixtures/node-descriptors.json'
/** Input and canvas notes retain their existing draft and topology rules. */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { Component } from 'vue'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'
import { CANVAS_NOTE_ACTIONS, type CanvasNoteActions } from '@/views/workflow/canvas/noteActions'

const api = vi.hoisted(() => ({
  getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn(),
  prepareNodeDebug: vi.fn(), executeNodeDebug: vi.fn(),
}))
const elementPlus = vi.hoisted(() => ({ message: vi.fn() }))
const route = vi.hoisted(() => ({ name: 'workflow-design', params: { workflowId: 'rich' }, query: {} as Record<string, string> }))
vi.mock('@/api/workflow', () => api)
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ replace: vi.fn() }), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: Object.assign(vi.fn(), { warning: elementPlus.message }), ElMessageBox: { confirm: vi.fn() } }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: {
  props: ['nodes', 'edges', 'readonly'], emits: ['select-node', 'select-edge', 'connect', 'update:nodes', 'update:edges', 'pane-context-menu', 'node-context-menu'],
  template: '<div data-testid="canvas"></div>',
} }))

beforeEach(() => {
  vi.clearAllMocks()
  api.listNodeDescriptors.mockResolvedValue(structuredClone(descriptorsFixture))
  route.name = 'workflow-design'
  route.params = { workflowId: 'rich' }
  route.query = {}
  api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow))
  api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true })
  api.validateWorkflow.mockResolvedValue({ definition: cloneWorkflow(richWorkflow), catalog: {}, warnings: [] })
})

function mountView() {
  return mount(WorkflowDesignerView as Component, {
    global: { stubs: { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } } },
  })
}
function canvasOf(wrapper: ReturnType<typeof mountView>) { return wrapper.getComponent(WorkflowCanvas) }
function draftOf(wrapper: ReturnType<typeof mountView>) {
  return JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
}
/** WorkflowCanvas 在本 spec 被 mock，便签不经真实渲染；直接取视图 provide 出来的动作验证写回。 */
function noteActionsOf(wrapper: ReturnType<typeof mountView>): CanvasNoteActions {
  const provides = (wrapper.vm as unknown as { $: { provides: Record<symbol, unknown> } }).$.provides
  return provides[CANVAS_NOTE_ACTIONS] as CanvasNoteActions
}
describe('伪输入/输出节点', () => {

  it('输入 → loop_a：只设 entry_point，不建真实边；画布出现虚线入口展示边', async () => {
    const wrapper = mountView()
    await flushPromises()
    // richWorkflow 的 entry_point 是 fetch：加载即有 __io_input__ → fetch 展示边。
    const before = canvasOf(wrapper).props('edges') as Array<{ id: string; source: string; target: string }>
    expect(before).toContainEqual(expect.objectContaining({ source: '__io_input__', target: 'fetch' }))
    canvasOf(wrapper).vm.$emit('connect', { source: '__io_input__', target: 'loop_a' })
    await flushPromises()
    const draft = draftOf(wrapper)
    expect(draft.entry_point).toBe('loop_a')
    expect(draft.edges).toHaveLength(richWorkflow.edges.length)
    const after = canvasOf(wrapper).props('edges') as Array<{ id: string; source: string; target: string }>
    expect(after).toContainEqual(expect.objectContaining({ source: '__io_input__', target: 'loop_a' }))
    expect(after.some(edge => edge.source === '__io_input__' && edge.target === 'fetch')).toBe(false)
  })


  it('输入 → loop body 成员被拒绝（LOOP_BODY_INVALID）', async () => {
    const wrapper = mountView()
    await flushPromises()
    canvasOf(wrapper).vm.$emit('connect', { source: '__io_input__', target: 'body_a' })
    await flushPromises()
    expect(elementPlus.message).toHaveBeenCalledWith(expect.stringContaining('loop'))
    expect(draftOf(wrapper).entry_point).toBe('fetch')
    expect(draftOf(wrapper).edges).toHaveLength(richWorkflow.edges.length)
  })





  it('picker 新建节点 outputs 为空数组：不预置结构化输出契约', async () => {
    const wrapper = mountView()
    await flushPromises()
    canvasOf(wrapper).vm.$emit('pane-context-menu', { clientX: 40, clientY: 60, flowPosition: { x: 5, y: 5 } })
    await flushPromises()
    await wrapper.get('[data-testid="ctx-item-add-node"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="node-picker-item-llm"]').trigger('click')
    await flushPromises()
    const created = draftOf(wrapper).nodes.find((node: { key: string }) => !['fetch', 'loop_a', 'body_a'].includes(node.key))
    expect(created).toBeTruthy()
    expect(created.outputs).toEqual([])
  })







  it('点击输入伪节点打开 Schema 弹窗而不是节点配置弹窗', async () => {
    const wrapper = mountView()
    await flushPromises()
    canvasOf(wrapper).vm.$emit('select-node', '__io_input__')
    await flushPromises()
    expect(wrapper.find('[data-testid="io-schema-title"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="node-json"]').exists()).toBe(false)
  })


  it('伪节点拖动写 ui_layout.pseudo，真实节点布局不受影响', async () => {
    const wrapper = mountView()
    await flushPromises()
    const canvas = canvasOf(wrapper)
    const moved = (canvas.props('nodes') as Array<{ id: string; position: { x: number; y: number } }>)
      .map(node => node.id === '__io_input__' ? { ...node, position: { x: 5, y: 6 } } : node)
    canvas.vm.$emit('update:nodes', moved)
    await flushPromises()
    const draft = draftOf(wrapper)
    expect(draft.ui_layout.pseudo.input).toEqual({ x: 5, y: 6 })
    expect(draft.ui_layout.nodes.fetch).toEqual({ x: 10, y: 20 })
    expect(draft.ui_layout.outputs ?? []).toEqual([])
  })


  it('保存 payload 的 definition.nodes 不含伪节点', async () => {
    const wrapper = mountView()
    await flushPromises()
    await wrapper.get('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(api.saveWorkflow).toHaveBeenCalled()
    const payload = api.saveWorkflow.mock.calls[0][1] as { nodes: Array<{ key: string }> }
    expect(payload.nodes.some(node => node.key.startsWith('__io'))).toBe(false)
  })
})

describe('画布便签', () => {
  it('右键添加注释 → ui_layout.comments；data 可 JSON 序列化，注入动作写回文本与删除', async () => {
    const wrapper = mountView()
    await flushPromises()
    const canvas = canvasOf(wrapper)
    canvas.vm.$emit('pane-context-menu', { clientX: 40, clientY: 60, flowPosition: { x: 111, y: 222 } })
    await flushPromises()
    await wrapper.get('[data-testid="ctx-item-add-comment"]').trigger('click')
    await flushPromises()
    let draft = draftOf(wrapper)
    expect(draft.ui_layout.comments).toHaveLength(1)
    expect(draft.ui_layout.comments[0]).toMatchObject({ x: 111, y: 222, width: 200, height: 120, text: '' })

    const noteNode = (canvas.props('nodes') as Array<{ id: string; data: unknown }>).find(node => node.id.startsWith('__note_'))
    expect(noteNode).toBeTruthy()
    // WorkflowCanvas 对 props.nodes 做 JSON 深拷贝：data 里混入函数就会被剥掉，便签变哑。
    expect(JSON.parse(JSON.stringify(noteNode!.data))).toEqual(noteNode!.data)

    const actions = noteActionsOf(wrapper)
    actions.onChange({ id: draft.ui_layout.comments[0].id, text: '巡检说明' })
    await flushPromises()
    draft = draftOf(wrapper)
    expect(draft.ui_layout.comments[0].text).toBe('巡检说明')
    actions.onRemove(draft.ui_layout.comments[0].id)
    await flushPromises()
    expect(draftOf(wrapper).ui_layout.comments).toHaveLength(0)
  })

  it('便签缩放动作把宽高写回 ui_layout.comments', async () => {
    const wrapper = mountView()
    await flushPromises()
    const canvas = canvasOf(wrapper)
    canvas.vm.$emit('pane-context-menu', { clientX: 40, clientY: 60, flowPosition: { x: 10, y: 20 } })
    await flushPromises()
    await wrapper.get('[data-testid="ctx-item-add-comment"]').trigger('click')
    await flushPromises()
    const id = draftOf(wrapper).ui_layout.comments[0].id
    noteActionsOf(wrapper).onResize({ id, width: 320, height: 180 })
    await flushPromises()
    expect(draftOf(wrapper).ui_layout.comments[0]).toMatchObject({ id, width: 320, height: 180 })
  })
})

it('descriptor failure keeps an existing document editable and blocks creation until an explicit retry succeeds', async () => {
  api.listNodeDescriptors.mockRejectedValueOnce(new Error('offline'))
  const wrapper = mountView()
  await flushPromises()
  const before = draftOf(wrapper)
  canvasOf(wrapper).vm.$emit('pane-context-menu', { clientX: 40, clientY: 60, flowPosition: { x: 5, y: 5 } })
  await flushPromises()
  await wrapper.get('[data-testid="ctx-item-add-node"]').trigger('click')
  await flushPromises()
  await wrapper.get('[data-testid="node-picker-item-llm"]').trigger('click')
  await flushPromises()
  expect(draftOf(wrapper)).toEqual(before)
  expect((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).readOnly).toBe(false)
  expect(wrapper.get('[data-testid="descriptors-error"]').text()).toContain('重试')
  await wrapper.get('[data-testid="descriptors-retry"]').trigger('click')
  await flushPromises()
  await wrapper.get('[data-testid="node-picker-item-llm"]').trigger('click')
  await flushPromises()
  expect(draftOf(wrapper).nodes).toHaveLength(before.nodes.length + 1)
})
