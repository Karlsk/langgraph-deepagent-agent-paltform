// @vitest-environment happy-dom
/**
 * 伪输入/输出节点端到端测试：注入与 END 边重映射、拖拽连线语义
 * （输入→X 设 entry_point；X→输出 生成 END 边并自动预检）、红线拒绝、
 * 伪节点/便签绝不进入 definition.nodes、ui_layout.pseudo/comments 持久化。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { Component } from 'vue'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'
import { CANVAS_NOTE_ACTIONS, type CanvasNoteActions } from '@/views/workflow/canvas/noteActions'

const api = vi.hoisted(() => ({
  getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(),
  prepareNodeDebug: vi.fn(), executeNodeDebug: vi.fn(),
}))
const elementPlus = vi.hoisted(() => ({ message: vi.fn() }))
const route = vi.hoisted(() => ({ name: 'workflow-design', params: { workflowId: 'rich' }, query: {} as Record<string, string> }))
vi.mock('@/api/workflow', () => api)
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ replace: vi.fn() }), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: { warning: elementPlus.message }, ElMessageBox: { confirm: vi.fn() } }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: {
  props: ['nodes', 'edges', 'readonly'], emits: ['select-node', 'select-edge', 'connect', 'update:nodes', 'update:edges', 'pane-context-menu', 'node-context-menu'],
  template: '<div data-testid="canvas"></div>',
} }))

beforeEach(() => {
  vi.clearAllMocks()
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
/** richWorkflow 里追加一个非 loop body、无条件出边的干净节点。 */
async function appendExtraNode(wrapper: ReturnType<typeof mountView>): Promise<void> {
  const draft = cloneWorkflow(richWorkflow)
  draft.nodes.push({ key: 'extra', type: 'python', name: 'extra', inputs: {}, config: { code: 'def main():\n    return {}', sandboxed: false }, outputs: [], is_answer: false })
  await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify(draft))
  await flushPromises()
}

describe('伪输入/输出节点', () => {
  it('画布注入两个伪节点并移除合成 END 节点；END 边显示为指向输出伪节点', async () => {
    const wrapper = mountView()
    await flushPromises()
    const nodes = canvasOf(wrapper).props('nodes') as Array<{ id: string }>
    expect(nodes.map(node => node.id)).toContain('__io_input__')
    expect(nodes.map(node => node.id)).toContain('__io_output__')
    expect(nodes.some(node => node.id === 'END')).toBe(false)
    const edges = canvasOf(wrapper).props('edges') as Array<{ target: string }>
    expect(edges.find(edge => edge.target === '__io_output__')).toBeTruthy()
    expect(draftOf(wrapper).nodes.some((node: { key: string }) => node.key.startsWith('__io'))).toBe(false)
  })

  it('输入 → loop_a：只设 entry_point，不建边', async () => {
    const wrapper = mountView()
    await flushPromises()
    canvasOf(wrapper).vm.$emit('connect', { source: '__io_input__', target: 'loop_a' })
    await flushPromises()
    const draft = draftOf(wrapper)
    expect(draft.entry_point).toBe('loop_a')
    expect(draft.edges).toHaveLength(richWorkflow.edges.length)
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

  it('extra → 输出：生成 END 边并自动预检', async () => {
    const wrapper = mountView()
    await flushPromises()
    await appendExtraNode(wrapper)
    canvasOf(wrapper).vm.$emit('connect', { source: 'extra', target: '__io_output__' })
    await flushPromises()
    const draft = draftOf(wrapper)
    expect(draft.edges).toContainEqual({ source: 'extra', target: 'END', condition: null, label: null })
    expect(api.validateWorkflow).toHaveBeenCalled()
  })

  it('已有条件出边的节点连输出被拒绝（GRAPH_TOPOLOGY_INVALID）', async () => {
    const wrapper = mountView()
    await flushPromises()
    canvasOf(wrapper).vm.$emit('connect', { source: 'fetch', target: '__io_output__' })
    await flushPromises()
    expect(elementPlus.message).toHaveBeenCalledWith(expect.stringContaining('条件'))
    expect(draftOf(wrapper).edges).toHaveLength(richWorkflow.edges.length)
  })

  it('body 成员连输出被拒绝（跨边界）', async () => {
    const wrapper = mountView()
    await flushPromises()
    canvasOf(wrapper).vm.$emit('connect', { source: 'body_a', target: '__io_output__' })
    await flushPromises()
    expect(elementPlus.message).toHaveBeenCalledWith(expect.stringContaining('跨边界'))
    expect(draftOf(wrapper).edges).toHaveLength(richWorkflow.edges.length)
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
