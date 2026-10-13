// @vitest-environment happy-dom
import descriptorsFixture from '../fixtures/node-descriptors.json'
/**
 * 伪输入/输出节点端到端测试：注入与 END 边重映射、拖拽连线语义
 * （输入→X 设 entry_point；X→输出 生成 END 边并自动预检）、红线拒绝、
 * 多输出节点的创建/绑定/删除、伪节点/便签绝不进入 definition.nodes、
 * ui_layout.pseudo/comments/outputs 持久化。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { Component } from 'vue'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import { autoOutputNodeId, outputNodeId } from '@/workflow/v2IoNodes'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import ConditionEdgeDialog from '@/views/workflow/canvas/ConditionEdgeDialog.vue'
import OutputFieldsEditor from '@/views/workflow/panel/OutputFieldsEditor.vue'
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
/** richWorkflow 里追加一个非 loop body、无条件出边的干净节点。 */
async function appendExtraNode(wrapper: ReturnType<typeof mountView>): Promise<void> {
  const draft = cloneWorkflow(richWorkflow)
  draft.nodes.push({ key: 'extra', type: 'python', name: 'extra', inputs: {}, config: { code: 'def main():\n    return {}', sandboxed: false }, outputs: [], is_answer: false })
  await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify(draft))
  await flushPromises()
}
/** 通过草稿 JSON 塞一个悬空输出节点，返回它的画布 id。 */
async function appendDanglingOutput(wrapper: ReturnType<typeof mountView>, id = 'out-1'): Promise<string> {
  const draft = draftOf(wrapper)
  draft.ui_layout.outputs = [...(draft.ui_layout.outputs ?? []), { id, source: null, x: 400, y: 0, fields: [] }]
  await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify(draft))
  await flushPromises()
  return outputNodeId(id)
}

describe('伪输入/输出节点', () => {
  it('画布注入输入节点与每个终端一个输出节点；END 边显示为指向该终端的输出节点', async () => {
    const wrapper = mountView()
    await flushPromises()
    const nodes = canvasOf(wrapper).props('nodes') as Array<{ id: string }>
    expect(nodes.map(node => node.id)).toContain('__io_input__')
    // richWorkflow 的唯一 END 边来自 loop_a；无存储条目 → END 边投影节点。
    expect(nodes.map(node => node.id)).toContain(autoOutputNodeId('loop_a'))
    expect(nodes.some(node => node.id === 'END')).toBe(false)
    const edges = canvasOf(wrapper).props('edges') as Array<{ source: string; target: string }>
    expect(edges.find(edge => edge.target === autoOutputNodeId('loop_a'))?.source).toBe('loop_a')
    expect(draftOf(wrapper).nodes.some((node: { key: string }) => node.key.startsWith('__io'))).toBe(false)
  })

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

  it('输出节点「添加字段」：空行保留可编辑（patch 回流不闪失），草稿不写 definition.outputs', async () => {
    const wrapper = mountView()
    await flushPromises()
    canvasOf(wrapper).vm.$emit('select-node', autoOutputNodeId('loop_a'))
    await flushPromises()
    await wrapper.get('[data-testid="output-field-add"]').trigger('click')
    await flushPromises()
    // 修复点：空 key 行此前被 sanitizeFields 剥掉，刚添加就消失，用户无从配置 → KIND_OUTPUTS_REQUIRED 死局。
    expect(wrapper.find('[data-testid="output-field-0-key"]').exists()).toBe(true)
    const draft = draftOf(wrapper)
    expect(draft.ui_layout.outputs).toHaveLength(1)
    expect(draft.ui_layout.outputs[0]).toMatchObject({ source: 'loop_a', fields: [{ key: '', ref: null, description: '' }] })
    expect(draft.outputs).toEqual(richWorkflow.outputs)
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

  it('无 END 边的新建节点不再自动派生输出节点；picker 建输出节点后连线生成 END 边、落库并自动预检', async () => {
    const wrapper = mountView()
    await flushPromises()
    await appendExtraNode(wrapper)
    // extra 没有出边也不再派生：输出节点只能由用户创建或来自既有 END 边。
    expect((canvasOf(wrapper).props('nodes') as Array<{ id: string }>).map(node => node.id)).not.toContain(autoOutputNodeId('extra'))
    canvasOf(wrapper).vm.$emit('pane-context-menu', { clientX: 40, clientY: 60, flowPosition: { x: 300, y: 120 } })
    await flushPromises()
    await wrapper.get('[data-testid="ctx-item-add-node"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="node-picker-item-output"]').trigger('click')
    await flushPromises()
    expect(draftOf(wrapper).ui_layout.outputs).toHaveLength(1)
    const canvasId = outputNodeId(draftOf(wrapper).ui_layout.outputs[0].id)
    canvasOf(wrapper).vm.$emit('connect', { source: 'extra', target: canvasId })
    await flushPromises()
    const draft = draftOf(wrapper)
    expect(draft.edges).toContainEqual({ source: 'extra', target: 'END', condition: null, label: null })
    expect(draft.ui_layout.outputs).toHaveLength(1)
    expect(draft.ui_layout.outputs[0]).toMatchObject({ source: 'extra', fields: [] })
    expect(api.validateWorkflow).toHaveBeenCalled()
  })

  it('删除真实节点：绑定它的已存储输出节点解绑为悬空，边一并清理不留幽灵', async () => {
    const wrapper = mountView()
    await flushPromises()
    await appendExtraNode(wrapper)
    const canvasId = await appendDanglingOutput(wrapper)
    canvasOf(wrapper).vm.$emit('connect', { source: 'extra', target: canvasId })
    await flushPromises()
    canvasOf(wrapper).vm.$emit('node-context-menu', { clientX: 30, clientY: 40, flowPosition: { x: 1, y: 2 }, nodeId: 'extra' })
    await flushPromises()
    await wrapper.get('[data-testid="ctx-item-remove"]').trigger('click')
    await flushPromises()
    const draft = draftOf(wrapper)
    expect(draft.nodes.some((node: { key: string }) => node.key === 'extra')).toBe(false)
    expect(draft.edges.some((edge: { source: string; target: string }) => edge.source === 'extra' || edge.target === 'extra')).toBe(false)
    expect(draft.ui_layout.outputs).toHaveLength(1)
    expect(draft.ui_layout.outputs[0]).toMatchObject({ id: 'out-1', source: null })
    const canvasNodes = (canvasOf(wrapper).props('nodes') as Array<{ id: string }>).map(node => node.id)
    expect(canvasNodes).toContain(outputNodeId('out-1'))
    expect(canvasNodes).not.toContain(autoOutputNodeId('extra'))
  })

  it('右键投影输出节点「删除输出节点」：连带删除 END 边且不再复活', async () => {
    const wrapper = mountView()
    await flushPromises()
    const canvasId = autoOutputNodeId('loop_a')
    canvasOf(wrapper).vm.$emit('node-context-menu', { clientX: 30, clientY: 40, flowPosition: { x: 1, y: 2 }, nodeId: canvasId })
    await flushPromises()
    await wrapper.get('[data-testid="ctx-item-remove"]').trigger('click')
    await flushPromises()
    const draft = draftOf(wrapper)
    expect(draft.edges.some((edge: { target: string }) => edge.target === 'END')).toBe(false)
    expect((canvasOf(wrapper).props('nodes') as Array<{ id: string }>).map(node => node.id)).not.toContain(canvasId)
    expect(draft.ui_layout.outputs ?? []).toEqual([])
  })

  it('边面板删除 END 边：认领它的已存储输出节点解绑为悬空而不是消失', async () => {
    const wrapper = mountView()
    await flushPromises()
    const draftBefore = draftOf(wrapper)
    draftBefore.ui_layout.outputs = [{ id: 'out-1', source: 'loop_a', x: 400, y: 0, fields: [{ key: 'collected', ref: ['nodes', 'loop_a', 'outputs', 'collected'], description: '' }] }]
    await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify(draftBefore))
    await flushPromises()
    await wrapper.get('[data-testid="edge-select-v2-edge-2"]').trigger('click')
    await flushPromises()
    // 选中边会直接打开边编辑弹窗；removeEdge 在弹窗打开时被禁用，先取消。
    wrapper.getComponent(ConditionEdgeDialog).vm.$emit('update:modelValue', false)
    await flushPromises()
    const removeButton = wrapper.findAll('button').find(button => button.text() === '删除边')
    expect(removeButton).toBeTruthy()
    await removeButton!.trigger('click')
    await flushPromises()
    const draft = draftOf(wrapper)
    expect(draft.edges.some((edge: { target: string }) => edge.target === 'END')).toBe(false)
    expect(draft.ui_layout.outputs).toHaveLength(1)
    expect(draft.ui_layout.outputs[0]).toMatchObject({ id: 'out-1', source: null })
    expect(draft.ui_layout.outputs[0].fields).toHaveLength(1)
    expect((canvasOf(wrapper).props('nodes') as Array<{ id: string }>).map(node => node.id)).toContain(outputNodeId('out-1'))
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

  it('悬空输出节点被连线后绑定终端', async () => {
    const wrapper = mountView()
    await flushPromises()
    await appendExtraNode(wrapper)
    const canvasId = await appendDanglingOutput(wrapper)
    canvasOf(wrapper).vm.$emit('connect', { source: 'extra', target: canvasId })
    await flushPromises()
    const draft = draftOf(wrapper)
    expect(draft.edges).toContainEqual({ source: 'extra', target: 'END', condition: null, label: null })
    expect(draft.ui_layout.outputs.find((node: { id: string }) => outputNodeId(node.id) === canvasId).source).toBe('extra')
  })

  it('连到已绑定其他终端的输出节点被拒绝，提示新建', async () => {
    const wrapper = mountView()
    await flushPromises()
    canvasOf(wrapper).vm.$emit('connect', { source: 'fetch', target: autoOutputNodeId('loop_a') })
    await flushPromises()
    expect(elementPlus.message).toHaveBeenCalledWith(expect.stringContaining('已绑定终端 Shared'))
    expect(draftOf(wrapper).edges).toHaveLength(richWorkflow.edges.length)
  })

  it('已有条件出边的节点连悬空输出节点被拒绝（GRAPH_TOPOLOGY_INVALID）', async () => {
    const wrapper = mountView()
    await flushPromises()
    const canvasId = await appendDanglingOutput(wrapper)
    canvasOf(wrapper).vm.$emit('connect', { source: 'fetch', target: canvasId })
    await flushPromises()
    expect(elementPlus.message).toHaveBeenCalledWith(expect.stringContaining('条件'))
    expect(draftOf(wrapper).edges).toHaveLength(richWorkflow.edges.length)
  })

  it('body 成员连输出被拒绝（跨边界）', async () => {
    const wrapper = mountView()
    await flushPromises()
    const canvasId = await appendDanglingOutput(wrapper)
    canvasOf(wrapper).vm.$emit('connect', { source: 'body_a', target: canvasId })
    await flushPromises()
    expect(elementPlus.message).toHaveBeenCalledWith(expect.stringContaining('跨边界'))
    expect(draftOf(wrapper).edges).toHaveLength(richWorkflow.edges.length)
  })

  it('右键「添加节点」→ 输出：生成悬空输出节点，不进 definition.nodes', async () => {
    const wrapper = mountView()
    await flushPromises()
    canvasOf(wrapper).vm.$emit('pane-context-menu', { clientX: 40, clientY: 60, flowPosition: { x: 300, y: 120 } })
    await flushPromises()
    await wrapper.get('[data-testid="ctx-item-add-node"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="node-picker-item-output"]').trigger('click')
    await flushPromises()
    const draft = draftOf(wrapper)
    expect(draft.ui_layout.outputs).toHaveLength(1)
    expect(draft.ui_layout.outputs[0]).toMatchObject({ source: null, x: 300, y: 120, fields: [] })
    expect(draft.nodes.map((node: { key: string }) => node.key)).toEqual(richWorkflow.nodes.map(node => node.key))
    expect((canvasOf(wrapper).props('nodes') as Array<{ id: string }>).map(node => node.id))
      .toContain(outputNodeId(draft.ui_layout.outputs[0].id))
  })

  it('删除输出节点：连带删除它绑定的 END 边', async () => {
    const wrapper = mountView()
    await flushPromises()
    const canvasId = await appendDanglingOutput(wrapper, 'out-del')
    const draftBefore = draftOf(wrapper)
    draftBefore.ui_layout.outputs[0].source = 'loop_a'
    await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify(draftBefore))
    await flushPromises()
    expect(draftOf(wrapper).edges).toContainEqual({ source: 'loop_a', target: 'END', condition: null, label: 'end' })
    const canvas = canvasOf(wrapper)
    canvas.vm.$emit('update:nodes', (canvas.props('nodes') as Array<{ id: string }>).filter(node => node.id !== canvasId))
    await flushPromises()
    const draft = draftOf(wrapper)
    expect(draft.ui_layout.outputs).toHaveLength(0)
    expect(draft.edges.some((edge: { target: string }) => edge.target === 'END')).toBe(false)
  })

  it('点击输入伪节点打开 Schema 弹窗而不是节点配置弹窗', async () => {
    const wrapper = mountView()
    await flushPromises()
    canvasOf(wrapper).vm.$emit('select-node', '__io_input__')
    await flushPromises()
    expect(wrapper.find('[data-testid="io-schema-title"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="node-json"]').exists()).toBe(false)
  })

  it('输出节点上编辑字段：引用落 ui_layout.outputs，definition.outputs 是并集', async () => {
    const wrapper = mountView()
    await flushPromises()
    canvasOf(wrapper).vm.$emit('select-node', autoOutputNodeId('loop_a'))
    await flushPromises()
    expect(wrapper.get('[data-testid="io-schema-title"]').text()).toBe('输出 Schema（outputs）')
    // richWorkflow 的 answer 没有唯一提供方（loop 的契约是 collected:list）→ 派生节点字段为空，answer 落进「未归属」。
    expect(wrapper.get('[data-testid="unclaimed-answer-verdict"]').text()).toContain('OUTPUT_KEY_UNPROJECTED')

    wrapper.findComponent(OutputFieldsEditor).vm.$emit('update:fields', [
      { key: 'collected', ref: ['nodes', 'loop_a', 'outputs', 'collected'], description: '汇总' },
    ])
    await flushPromises()
    const draft = draftOf(wrapper)
    expect(draft.ui_layout.outputs).toHaveLength(1)
    expect(draft.ui_layout.outputs[0]).toMatchObject({
      source: 'loop_a',
      fields: [{ key: 'collected', ref: ['nodes', 'loop_a', 'outputs', 'collected'], description: '汇总' }],
    })
    // 新字段 required=false 且类型由引用推导；未归属的旧 answer 原样保留，required 不被降级。
    expect(draft.outputs).toEqual([
      { key: 'collected', type: 'list', required: false, default: null, description: '汇总' },
      richWorkflow.outputs[0],
    ])
    expect(wrapper.find('[data-testid="unclaimed-answer"]').exists()).toBe(true)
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

  it('拖动兜底派生的输出节点即物化落库', async () => {
    const wrapper = mountView()
    await flushPromises()
    const canvas = canvasOf(wrapper)
    const moved = (canvas.props('nodes') as Array<{ id: string; position: { x: number; y: number } }>)
      .map(node => node.id === autoOutputNodeId('loop_a') ? { ...node, position: { x: 88, y: 99 } } : node)
    canvas.vm.$emit('update:nodes', moved)
    await flushPromises()
    const draft = draftOf(wrapper)
    expect(draft.ui_layout.outputs).toHaveLength(1)
    expect(draft.ui_layout.outputs[0]).toMatchObject({ source: 'loop_a', x: 88, y: 99 })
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
