// @vitest-environment happy-dom
/**
 * WorkflowListView 卡片列表页测试：
 * - 挂载真实 WorkflowAppCard，stub 创建弹窗与试运行弹窗；
 * - mock `@/api/workflow` 的 listWorkflows / deleteWorkflow；
 * - 验证三态（加载 / 空 / 错误）、筛选、卡片导航与删除确认。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { resourceCardStubs } from './helpers/resourceCardStubs'
import WebAgentResourceGrid from '@/components/WebAgentResourceGrid.vue'

import WorkflowList from '@/views/workflow/WorkflowListView.vue'
import type { WorkflowSummary } from '@/api/workflow'

const { elMessageMock, elMessageBoxMock } = vi.hoisted(() => {
  const fn = vi.fn()
  return {
    elMessageMock: Object.assign(fn, { error: vi.fn(), success: vi.fn(), warning: vi.fn() }),
    elMessageBoxMock: { confirm: vi.fn() },
  }
})

vi.mock('element-plus', () => ({ ElMessage: elMessageMock, ElMessageBox: elMessageBoxMock }))

const { apiMock } = vi.hoisted(() => ({
  apiMock: { listWorkflows: vi.fn(), deleteWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn() },
}))
vi.mock('@/api/workflow', () => apiMock)

const routerPushMock = vi.fn()
vi.mock('vue-router', () => ({ useRouter: () => ({ push: routerPushMock }) }))

const CreateDialogStub = defineComponent({
  name: 'WorkflowCreateDialog',
  emits: ['created'],
  data: () => ({ opened: 0 }),
  methods: { open() { this.opened += 1 } },
  template: `<div class="create-dialog-stub" :data-opened="opened">
    <button data-testid="stub-created" @click="$emit('created', { workflowId: 'wf_new_1a2b', kind: 'chat', name: '新流程', description: '来自弹窗' })">emit</button>
  </div>`,
})

const ROWS: WorkflowSummary[] = [
  { workflow_id: 'wf-alpha', name: 'Alpha 巡检', kind: 'task', node_count: 3, entry_point: 'start', description: 'Alpha workflow', status: 'published', version: 4 },
  { workflow_id: 'wf-beta', kind: 'chat', node_count: 5, entry_point: 'init', status: 'draft', version: 1 },
  { workflow_id: 'wf-gamma', name: 'Gamma', kind: 'task', node_count: 1, entry_point: 'run', description: 'Gamma pipeline' },
]

function mountPage(): VueWrapper {
  return mount(WorkflowList, {
    global: {
      stubs: { ...resourceCardStubs, WorkflowExecuteDialog: true, WorkflowCreateDialog: CreateDialogStub },
      directives: { loading: () => undefined },
    },
  })
}

function card(wrapper: VueWrapper, id: string) {
  return wrapper.get(`[data-testid="workflow-card-${id}"]`)
}

beforeEach(() => {
  vi.clearAllMocks()
  elMessageBoxMock.confirm.mockReset()
  elMessageBoxMock.confirm.mockResolvedValue(undefined)
  apiMock.listWorkflows.mockResolvedValue(ROWS.map((row) => ({ ...row })))
  apiMock.deleteWorkflow.mockResolvedValue(null)
})

describe('WorkflowListView 卡片列表', () => {
  it('挂载调 listWorkflows() 并为每行渲染一张卡片（名称 / ID / 元信息）', async () => {
    const wrapper = mountPage()
    await flushPromises()

    expect(apiMock.listWorkflows).toHaveBeenCalledTimes(1)
    expect(wrapper.findAll('[data-testid^="workflow-card-"]')).toHaveLength(3)
    expect(card(wrapper, 'wf-alpha').text()).toContain('Alpha 巡检')
    expect(card(wrapper, 'wf-alpha').text()).not.toContain('wf-alpha')
    expect(card(wrapper, 'wf-alpha').text()).toContain('已发布')
    expect(card(wrapper, 'wf-alpha').text()).toContain('v4')
    expect(card(wrapper, 'wf-alpha').text()).toContain('Alpha workflow')
    // 无 name 时回落到 workflow_id，无描述时给占位文案
    expect(card(wrapper, 'wf-beta').text()).toContain('wf-beta')
    expect(card(wrapper, 'wf-beta').text()).toContain('暂无描述')
    expect(card(wrapper, 'wf-beta').attributes('data-kind')).toBe('chat')
  })

  it('空数组 → 展示空态引导，不渲染卡片', async () => {
    apiMock.listWorkflows.mockResolvedValue([])
    const wrapper = mountPage()
    await flushPromises()

    expect(wrapper.get('.web-agent-resource-grid__empty').text()).toContain('新建工作流')
    expect(wrapper.findAll('[data-testid^="workflow-card-"]')).toHaveLength(0)
  })

  it('listWorkflows reject → 展示错误态，不白屏', async () => {
    apiMock.listWorkflows.mockRejectedValue(new Error('network error'))
    const wrapper = mountPage()
    await flushPromises()

    expect(wrapper.find('[role=alert]').exists()).toBe(true)
    expect(wrapper.findAll('[data-testid^="workflow-card-"]')).toHaveLength(0)
  })

  it('关键字筛选命中名称 / ID / 描述，未命中给筛选空态', async () => {
    const wrapper = mountPage()
    await flushPromises()

    await wrapper.get('[data-testid="workflow-search"]').setValue('gamma pipeline')
    expect(wrapper.findAll('[data-testid^="workflow-card-"]')).toHaveLength(1)
    expect(card(wrapper, 'wf-gamma').text()).toContain('Gamma pipeline')

    await wrapper.get('[data-testid="workflow-search"]').setValue('不存在的流程')
    expect(wrapper.findAll('[data-testid^="workflow-card-"]')).toHaveLength(0)
    expect(wrapper.get('.web-agent-resource-grid__empty').text()).toContain('没有匹配')
  })

  it('类型筛选只显示对应 kind', async () => {
    const wrapper = mountPage()
    await flushPromises()

    await wrapper.get('[data-testid="workflow-kind-chat"]').trigger('click')
    expect(wrapper.findAll('[data-testid^="workflow-card-"]')).toHaveLength(1)
    expect(card(wrapper, 'wf-beta').text()).toContain('wf-beta')

    await wrapper.get('[data-testid="workflow-kind-all"]').trigger('click')
    expect(wrapper.findAll('[data-testid^="workflow-card-"]')).toHaveLength(3)
  })

  it('卡片「编排」→ 设计器路由；日志 / 监测 / API → 对应子页', async () => {
    const wrapper = mountPage()
    await flushPromises()

    await card(wrapper, 'wf-alpha').get('button[aria-label="编排：Alpha 巡检"]').trigger('click')
    expect(routerPushMock).toHaveBeenLastCalledWith({ name: 'workflow-design', params: { workflowId: 'wf-alpha' } })

    await menuAction(card(wrapper, 'wf-alpha'), '日志').trigger('click')
    expect(routerPushMock).toHaveBeenLastCalledWith('/workflow/wf-alpha/logs')

    await menuAction(card(wrapper, 'wf-alpha'), '监测').trigger('click')
    expect(routerPushMock).toHaveBeenLastCalledWith('/workflow/wf-alpha/monitoring')

    await menuAction(card(wrapper, 'wf-alpha'), '访问 API').trigger('click')
    expect(routerPushMock).toHaveBeenLastCalledWith('/workflow/wf-alpha/api')
  })

  it('task 卡片「试运行」→ 打开对话框并传入 workflow_id', async () => {
    const wrapper = mountPage()
    await flushPromises()

    await menuAction(card(wrapper, 'wf-alpha'), '试运行').trigger('click')
    await flushPromises()

    const dialog = wrapper.findComponent({ name: 'WorkflowExecuteDialog' })
    expect(dialog.exists()).toBe(true)
    expect(dialog.props('workflowId')).toBe('wf-alpha')
  })

  it('chat卡片不提供task试运行，主入口仍进入编排', async () => {
    const wrapper = mountPage()
    await flushPromises()
    expect(card(wrapper, 'wf-beta').findAll('button').some(button => button.text() === '试运行')).toBe(false)
    await card(wrapper, 'wf-beta').get('button[aria-label="编排：wf-beta"]').trigger('click')
    expect(routerPushMock).toHaveBeenLastCalledWith({ name: 'workflow-design', params: { workflowId: 'wf-beta' } })
    expect(wrapper.findComponent({ name: 'WorkflowExecuteDialog' }).exists()).toBe(false)
  })

  it('点「删除」→ useConfirm 确认后调 deleteWorkflow(id)，成功 refresh', async () => {
    const wrapper = mountPage()
    await flushPromises()

    await menuAction(card(wrapper, 'wf-alpha'), '删除').trigger('click')
    expect(elMessageBoxMock.confirm).toHaveBeenCalledWith(
      expect.stringContaining('wf-alpha'),
      expect.any(String),
      expect.anything(),
    )
    await flushPromises()

    expect(apiMock.deleteWorkflow).toHaveBeenCalledWith('wf-alpha')
    expect(apiMock.listWorkflows).toHaveBeenCalledTimes(2)
  })

  it('删除取消：不调 deleteWorkflow，列表不刷新', async () => {
    elMessageBoxMock.confirm.mockRejectedValue('cancel')
    const wrapper = mountPage()
    await flushPromises()

    await menuAction(card(wrapper, 'wf-alpha'), '删除').trigger('click')
    await flushPromises()

    expect(apiMock.deleteWorkflow).not.toHaveBeenCalled()
    expect(apiMock.listWorkflows).toHaveBeenCalledTimes(1)
  })
})

describe('WorkflowListView 新建入口', () => {
  it('「新建工作流」打开创建弹窗；弹窗提交后带 query 跳新建编排', async () => {
    const wrapper = mountPage()
    await flushPromises()

    await wrapper.get('[data-testid="workflow-create-open"]').trigger('click')
    expect(wrapper.findComponent(CreateDialogStub).vm.opened).toBe(1)

    await wrapper.get('[data-testid="stub-created"]').trigger('click')
    expect(routerPushMock).toHaveBeenCalledWith({
      name: 'workflow-new-design',
      query: { workflowId: 'wf_new_1a2b', kind: 'chat', name: '新流程', description: '来自弹窗' },
    })
  })

  it('「刷新」重新拉取列表', async () => {
    const wrapper = mountPage()
    await flushPromises()

    await wrapper.get('[data-testid="workflow-refresh"]').trigger('click')
    await flushPromises()
    expect(apiMock.listWorkflows).toHaveBeenCalledTimes(2)
  })

  it('不再发旧权限查询（团队成员均可管理）', async () => {
    const wrapper = mountPage()
    await flushPromises()

    expect(apiMock.getWorkflowCapabilities).not.toHaveBeenCalled()
    expect(wrapper.find('[data-testid="workflow-create-open"]').exists()).toBe(true)
  })
})

function menuAction(wrapper: ReturnType<typeof card>, text: string) {
  const button = wrapper.findAll('button').find(button => button.text() === text)
  if (!button) throw new Error(`missing action ${text}`)
  return button
}
it('offers a grid creation entry sharing the original unsaved creation flow', async () => {
  const wrapper = mountPage()
  await flushPromises()
  expect(wrapper.find('[data-testid="workflow-create-card"]').exists()).toBe(true)
  await wrapper.get('[data-testid="workflow-create-card"]').trigger('click')
  expect(wrapper.findComponent(CreateDialogStub).vm.opened).toBe(1)
  expect(routerPushMock).not.toHaveBeenCalled()
  wrapper.unmount()
})
it('keeps the latest full-list result when a slower refresh finishes after another one', async () => {
  let resolveA!: (rows: WorkflowSummary[]) => void
  let resolveB!: (rows: WorkflowSummary[]) => void
  apiMock.listWorkflows.mockResolvedValueOnce(ROWS).mockImplementationOnce(() => new Promise(resolve => { resolveA = resolve })).mockImplementationOnce(() => new Promise(resolve => { resolveB = resolve }))
  const wrapper = mountPage()
  await flushPromises()
  const grid = wrapper.findComponent(WebAgentResourceGrid)
  expect(grid.exists()).toBe(true)
  grid.vm.$emit('retry')
  grid.vm.$emit('retry')
  resolveB([ROWS[1]!])
  await flushPromises()
  resolveA([ROWS[0]!])
  await flushPromises()
  expect(wrapper.findAll('[data-testid^="workflow-card-"]')).toHaveLength(1)
  expect(card(wrapper, 'wf-beta').text()).toContain('wf-beta')
  expect(wrapper.find('[role=alert]').exists()).toBe(false)
  wrapper.unmount()
})
it('does not show a successful empty state on a failed initial read', async () => {
  apiMock.listWorkflows.mockRejectedValueOnce(new Error('offline'))
  const wrapper = mountPage()
  await flushPromises()
  expect(wrapper.find('[role=alert]').exists()).toBe(true)
  expect(wrapper.find('.web-agent-resource-grid__empty').exists()).toBe(false)
  wrapper.unmount()
})
