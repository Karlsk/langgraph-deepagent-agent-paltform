// @vitest-environment happy-dom
import descriptorsFixture from '../fixtures/node-descriptors.json'
/**
 * WorkflowDesignerView 画布右键菜单端到端测试：
 * pane 菜单 → 节点选择弹窗 → 节点建在右键坐标；导出/导入 DSL；粘贴锚点；节点菜单动作。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { Component } from 'vue'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'

const api = vi.hoisted(() => ({
  getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn(),
  prepareWorkflowSnippet: vi.fn(), prepareNodeDebug: vi.fn(), executeNodeDebug: vi.fn(),
}))
const route = vi.hoisted(() => ({ name: 'workflow-design', params: { workflowId: 'rich' }, query: {} as Record<string, string> }))
vi.mock('@/api/workflow', () => api)
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ replace: vi.fn() }), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: { confirm: vi.fn() } }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: {
  props: ['nodes', 'edges', 'readonly'], emits: ['select-node', 'select-edge', 'connect', 'pane-context-menu', 'node-context-menu'],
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

describe('画布右键菜单', () => {
  it('空白处右键 → 添加节点 → picker 选中后节点落在右键 flow 坐标上', async () => {
    const wrapper = mountView()
    await flushPromises()
    const canvas = canvasOf(wrapper)
    canvas.vm.$emit('pane-context-menu', { clientX: 240, clientY: 160, flowPosition: { x: 555, y: 666 } })
    await flushPromises()
    expect(wrapper.get('[data-testid="canvas-context-menu"]').text()).toContain('添加节点')
    expect(wrapper.get('[data-testid="canvas-context-menu"]').text()).toContain('导出 DSL')
    expect(wrapper.get('[data-testid="canvas-context-menu"]').text()).toContain('导入 DSL')

    await wrapper.get('[data-testid="ctx-item-add-node"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="canvas-context-menu"]').exists()).toBe(false)
    // 6 个节点类型 + 1 个「输出」条目（richWorkflow 是 task）
    expect(wrapper.findAll('[data-testid^="node-picker-item-"]')).toHaveLength(7)
    await wrapper.get('[data-testid="node-picker-item-llm"]').trigger('click')
    await flushPromises()
    const draft = JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
    const added = draft.nodes.at(-1)
    // key 是系统生成的 uuid，展示名按类型计数
    expect(added).toMatchObject({ type: 'llm', name: 'LLM 1' })
    expect(added.key).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/)
    expect(draft.ui_layout.nodes[added.key]).toEqual({ x: 555, y: 666 })
  })

  it('Escape / 节点菜单外动作都会关闭菜单', async () => {
    const wrapper = mountView()
    await flushPromises()
    const canvas = canvasOf(wrapper)
    canvas.vm.$emit('pane-context-menu', { clientX: 10, clientY: 10, flowPosition: { x: 0, y: 0 } })
    await flushPromises()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await flushPromises()
    expect(wrapper.find('[data-testid="canvas-context-menu"]').exists()).toBe(false)
  })

  it('节点上右键 → 配置节点 / 删除节点', async () => {
    const wrapper = mountView()
    await flushPromises()
    const canvas = canvasOf(wrapper)
    canvas.vm.$emit('node-context-menu', { clientX: 30, clientY: 30, flowPosition: { x: 1, y: 1 }, nodeId: 'fetch' })
    await flushPromises()
    expect(wrapper.find('[data-testid="ctx-item-configure"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="ctx-item-remove"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="ctx-item-remove"]').text()).toContain('删除节点')

    await wrapper.get('[data-testid="ctx-item-configure"]').trigger('click')
    await flushPromises()
    expect((wrapper.get('[data-testid="node-json"]').element as HTMLTextAreaElement).value).toContain('"key": "fetch"')

    canvas.vm.$emit('node-context-menu', { clientX: 30, clientY: 30, flowPosition: { x: 1, y: 1 }, nodeId: 'body_a' })
    await flushPromises()
    await wrapper.get('[data-testid="ctx-item-remove"]').trigger('click')
    await flushPromises()
    const draft = JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
    expect(draft.nodes.some((node: { key: string }) => node.key === 'body_a')).toBe(false)
  })

  it('loop 节点与不可调试类型的「测试运行」禁用并给出原因', async () => {
    const wrapper = mountView()
    await flushPromises()
    const canvas = canvasOf(wrapper)
    canvas.vm.$emit('node-context-menu', { clientX: 30, clientY: 30, flowPosition: { x: 1, y: 1 }, nodeId: 'loop_a' })
    await flushPromises()
    expect(wrapper.get('[data-testid="ctx-item-test-run"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="ctx-item-test-run"]').text()).toContain('loop 容器请使用 Task 试运行')

    canvas.vm.$emit('node-context-menu', { clientX: 30, clientY: 30, flowPosition: { x: 1, y: 1 }, nodeId: 'fetch' })
    await flushPromises()
    expect(wrapper.get('[data-testid="ctx-item-test-run"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="ctx-item-test-run"]').text()).toContain('该节点类型暂不支持临时调试')
  })

  it('测试运行 → 选中节点并切到 lastrun 调试面板', async () => {
    const wrapper = mountView()
    await flushPromises()
    const canvas = canvasOf(wrapper)
    canvas.vm.$emit('node-context-menu', { clientX: 30, clientY: 30, flowPosition: { x: 1, y: 1 }, nodeId: 'body_a' })
    await flushPromises()
    await wrapper.get('[data-testid="ctx-item-test-run"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="node-debug-panel"]').exists()).toBe(true)
  })

  it('导出 DSL 打开预览弹窗展示当前草稿', async () => {
    const wrapper = mountView()
    await flushPromises()
    canvasOf(wrapper).vm.$emit('pane-context-menu', { clientX: 10, clientY: 10, flowPosition: { x: 0, y: 0 } })
    await flushPromises()
    await wrapper.get('[data-testid="ctx-item-export-dsl"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="workflow-preview"]').text()).toContain('"schema_version": "2"')
  })

  it('导入 DSL：合法文档替换画布草稿，非法文档留在弹窗内', async () => {
    const wrapper = mountView()
    await flushPromises()
    canvasOf(wrapper).vm.$emit('pane-context-menu', { clientX: 10, clientY: 10, flowPosition: { x: 0, y: 0 } })
    await flushPromises()
    await wrapper.get('[data-testid="ctx-item-import-dsl"]').trigger('click')
    await flushPromises()

    await wrapper.get('[data-testid="dsl-import-text"]').setValue('{bad')
    await wrapper.get('[data-testid="dsl-import-confirm"]').trigger('click')
    expect(wrapper.get('[data-testid="dsl-import-error"]').text()).toContain('JSON')
    expect(JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).workflow_id).toBe('rich')

    const next = cloneWorkflow(richWorkflow)
    next.description = 'imported by dsl'
    await wrapper.get('[data-testid="dsl-import-text"]').setValue(JSON.stringify(next))
    await wrapper.get('[data-testid="dsl-import-confirm"]').trigger('click')
    await flushPromises()
    expect(JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).description).toBe('imported by dsl')
  })

  it('「粘贴到这里」把右键坐标作为锚点应用片段', async () => {
    const wrapper = mountView()
    await flushPromises()
    const canvas = canvasOf(wrapper)
    api.prepareWorkflowSnippet.mockResolvedValue({
      ready_to_apply: true,
      prepared: { nodes: [{ key: 'pasted_llm', type: 'llm', name: 'pasted_llm', inputs: {}, config: {}, outputs: [], is_answer: false }], edges: [], layout: { pasted_llm: { x: 40, y: 60 } } },
      key_mapping: {}, requirements: [], variables: [], remaining_dependencies: [], blocking_issues: [], draft_issues: [], warnings: [],
      target_hash: 't', snippet_hash: 's', limits: { max_nodes: 50, max_edges: 100 },
    })
    canvas.vm.$emit('pane-context-menu', { clientX: 90, clientY: 70, flowPosition: { x: 321, y: 123 } })
    await flushPromises()
    await wrapper.get('[data-testid="ctx-item-paste-here"]').trigger('click')
    await flushPromises()

    await wrapper.get('[data-testid="snippet-paste-text"]').setValue('{"format":"workflow-snippet","snippet_version":1,"schema_version":"2","source":{"workflow_id":"other","kind":"task"},"dependencies":[],"nodes":[],"edges":[],"layout":{}}')
    await wrapper.get('[data-testid="snippet-prepare"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="snippet-apply"]').trigger('click')
    await flushPromises()

    const draft = JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
    expect(draft.nodes.some((node: { key: string }) => node.key === 'pasted_llm')).toBe(true)
    expect(draft.ui_layout.nodes.pasted_llm).toEqual({ x: 321, y: 123 })
  })

  it('草稿无效时提示条给出具体原因，添加节点与导入 DSL 菜单项禁用并沿用该原因', async () => {
    const wrapper = mountView()
    await flushPromises()
    await wrapper.get('[data-testid="workflow-json"]').setValue('{broken')
    await flushPromises()
    expect(wrapper.get('[data-testid="draft-blockers"]').text()).toContain('工作流 JSON 有语法错误')
    canvasOf(wrapper).vm.$emit('pane-context-menu', { clientX: 10, clientY: 10, flowPosition: { x: 0, y: 0 } })
    await flushPromises()
    expect(wrapper.get('[data-testid="ctx-item-add-node"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="ctx-item-add-node"]').text()).toContain('工作流 JSON 有语法错误')
    expect(wrapper.get('[data-testid="ctx-item-import-dsl"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="ctx-item-export-dsl"]').attributes('disabled')).toBeUndefined()
    // 修复 JSON 后提示条与禁用一起解除
    await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify(cloneWorkflow(richWorkflow)))
    await flushPromises()
    expect(wrapper.find('[data-testid="draft-blockers"]').exists()).toBe(false)
    canvasOf(wrapper).vm.$emit('pane-context-menu', { clientX: 10, clientY: 10, flowPosition: { x: 0, y: 0 } })
    await flushPromises()
    expect(wrapper.get('[data-testid="ctx-item-add-node"]').attributes('disabled')).toBeUndefined()
  })
})

describe('工具栏属性与 Secrets 弹窗', () => {
  it('属性弹窗：入口节点切换写入草稿，已保存工作流 kind 只读', async () => {
    const wrapper = mountView()
    await flushPromises()
    await wrapper.get('[data-testid="properties-button"]').trigger('click')
    await wrapper.get('[data-testid="entry-point-select"]').setValue('body_a')
    const draft = JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
    expect(draft.entry_point).toBe('body_a')
    expect(wrapper.get('[data-testid="meta-kind"]').attributes('disabled')).toBeDefined()
    expect(wrapper.text()).toContain('首次保存后类型不可修改')
  })

  it('Secrets 弹窗新增引用净化后写入草稿', async () => {
    const wrapper = mountView()
    await flushPromises()
    await wrapper.get('[data-testid="secrets-button"]').trigger('click')
    await wrapper.get('[data-testid="secret-add-button"]').trigger('click')
    await wrapper.get('[data-testid="secret-name"]').setValue('slack')
    await wrapper.get('[data-testid="secret-ref"]').setValue('SLACK_TOKEN')
    await wrapper.get('[data-testid="secret-form-confirm"]').trigger('click')
    await flushPromises()
    const draft = JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
    expect(draft.secrets).toEqual({ token: { env: 'API_TOKEN' }, slack: { env: 'SLACK_TOKEN' } })
  })
})
