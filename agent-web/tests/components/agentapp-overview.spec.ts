// @vitest-environment happy-dom
/**
 * AgentAppOverview 总览页测试（/agentapp 只读概念页）：
 * - stub Element Plus 组件，挂载真实AgentAppCard/共享Grid；
 * - mock `@/api/agentapps` 的 listAgentApps（零网络）与 vue-router.push；
 * - 覆盖：挂载拉取 + 统计卡数值 / 只读卡片渲染 / 「管理」跳转分流
 *   （deepagents → /agent；workflow → 精确绑定图）/ 刷新重拉。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'

import AgentAppCard from '@/views/agent/AgentAppCard.vue'
import { resourceCardStubs } from '../helpers/resourceCardStubs'
import AgentAppOverview from '@/views/agent/AgentAppOverview.vue'
import type { AgentAppRow } from '@/api/agentapps'

/** vue-router mock：useRouter().push 收敛为 pushMock，断言跳转目标 */
const { pushMock } = vi.hoisted(() => ({ pushMock: vi.fn() }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: pushMock }),
}))

const { apiMock } = vi.hoisted(() => ({
  apiMock: { listAgentApps: vi.fn() },
}))
vi.mock('@/api/agentapps', () => apiMock)
const workflowMock = vi.hoisted(() => ({ listWorkflows: vi.fn() }))
vi.mock('@/api/workflow', () => workflowMock)

/**
 * 3 行 mock：2 已发布 + 1 草稿；含一行非 deepagents 引擎
 * （未来 workflow 类型的「管理」禁用分支）。
 */
const ROWS: AgentAppRow[] = [
  {
    id: 1,
    name: 'customer-support',
    system_prompt: '你是客服助手。',
    allowed_tools: null,
    model: null,
    skill_names: [],
    subagent_names: [],
    mcp_server_names: [],
    interrupt_on: {},
    permission_preset: null,
    permission_group_id: null,
    engine: 'deepagents',
    workflow_id: null,
    workflow_version: null,
    status: 'published',
    published_hash: 'ph-1',
    agent_dir: 'agents/customer-support',
    workspace_hash: 'wh-1',
    agent_workspace_status: 'ready',
    version: 2,
    created_by: 'admin',
  },
  {
    id: 2,
    name: 'code-helper',
    system_prompt: '你是代码助手。',
    allowed_tools: null,
    model: null,
    skill_names: [],
    subagent_names: [],
    mcp_server_names: [],
    interrupt_on: {},
    permission_preset: null,
    permission_group_id: null,
    engine: 'deepagents',
    workflow_id: null,
    workflow_version: null,
    status: 'draft',
    published_hash: null,
    agent_dir: null,
    workspace_hash: null,
    agent_workspace_status: 'pending',
    version: 1,
    created_by: 'admin',
  },
  {
    id: 3,
    name: 'flow-runner',
    system_prompt: '工作流引擎应用。',
    allowed_tools: null,
    model: null,
    skill_names: [],
    subagent_names: [],
    mcp_server_names: [],
    interrupt_on: {},
    permission_preset: null,
    permission_group_id: null,
    engine: 'workflow',
    workflow_id: 'flow-runner-wf',
    workflow_version: 1,
    status: 'published',
    published_hash: 'ph-3',
    agent_dir: null,
    workspace_hash: null,
    agent_workspace_status: 'pending',
    version: 1,
    created_by: 'admin',
  },
]

const ElButtonStub = defineComponent({
  name: 'ElButton',
  props: { loading: Boolean, disabled: Boolean },
  emits: ['click'],
  setup(props, { emit, slots, attrs }) {
    return () =>
      h(
        'button',
        {
          class: attrs.class,
          'data-loading': props.loading ? 'true' : 'false',
          'data-disabled': props.disabled ? 'true' : 'false',
          onClick: () => emit('click'),
        },
        slots.default ? slots.default() : undefined,
      )
  },
})

const ElInputStub = defineComponent({
  props: ['modelValue', 'placeholder'], emits: ['update:modelValue'],
  setup(props, { emit }) { return () => h('input', { value: props.modelValue, placeholder: props.placeholder, onInput: (event: Event) => emit('update:modelValue', (event.target as HTMLInputElement).value) }) },
})

function mountPage(): VueWrapper {
  return mount(AgentAppOverview, {
    global: {
      stubs: {
        ...resourceCardStubs,
        ElButton: ElButtonStub,
        ElInput: ElInputStub,
        ElIcon: true,
      },
      directives: { loading: () => undefined },
    },
  })
}

function findButton(wrapper: VueWrapper, text: string) {
  const button = wrapper.findAll('button').find((item) => item.text().includes(text))
  if (!button) {
    throw new Error(`button "${text}" not found`)
  }
  return button
}

/** 定位第 rowIdx 行的「管理」按钮（操作列按列聚合） */
function findManageButton(wrapper: VueWrapper, rowIdx: number) {
  return wrapper.findAllComponents(AgentAppCard)[rowIdx]!.get('button[aria-label^="管理："]')
}

beforeEach(() => {
  vi.clearAllMocks()
  pushMock.mockReset()
  apiMock.listAgentApps.mockReset().mockImplementation(async () => ROWS.map((row) => ({ ...row })))
  workflowMock.listWorkflows.mockReset().mockResolvedValue([{ workflow_id:'flow-runner-wf',kind:'chat',status:'draft',version:7,node_count:2,entry_point:'init' }])
})

describe('AgentAppOverview 总览页（只读概念页）', () => {
  it('挂载调 listAgentApps；统计卡数值 = 总数 3 / 已发布 2 / 草稿 1', async () => {
    const wrapper = mountPage()
    await flushPromises()

    expect(apiMock.listAgentApps).toHaveBeenCalledTimes(1)

    // 统计卡：3 张卡依次是 总数 / 已发布 / 草稿
    const cards = wrapper.findAll('.overview-stats__card')
    expect(cards).toHaveLength(3)
    expect(cards[0].text()).toContain('3')
    expect(cards[0].text()).toContain('总数')
    expect(cards[1].text()).toContain('2')
    expect(cards[1].text()).toContain('已发布')
    expect(cards[2].text()).toContain('1')
    expect(cards[2].text()).toContain('草稿')
  })

  it('只读卡片保留全部App身份、状态与只读职责', async () => {
    const wrapper = mountPage()
    await flushPromises()

    const data = wrapper.findAllComponents(AgentAppCard).map(card => card.props('app'))
    expect(data).toHaveLength(3)

    // 5 列：名称 / 类型 / 状态 / 版本 / 操作
    expect(wrapper.findAllComponents(AgentAppCard)).toHaveLength(3)

    // 名称全部渲染
    expect(wrapper.text()).toContain('customer-support')
    expect(wrapper.text()).toContain('code-helper')
    expect(wrapper.text()).toContain('flow-runner')

    // 类型列：deepagents → 「Agent」；其他引擎原样展示
    expect(wrapper.text()).toContain('Agent')
    expect(wrapper.text()).toContain('工作流应用')

    // 状态 tag：已发布 / 草稿
    expect(wrapper.text()).toContain('已发布')
    expect(wrapper.text()).toContain('草稿')

    // 只读页不含任何写操作按钮（描述文案提及「发布」属预期，只断言按钮层）
    const buttonTexts = wrapper.findAll('button').map((b) => b.text())
    expect(buttonTexts.some((text) => text.includes('发布'))).toBe(false)
    expect(buttonTexts.some((text) => text.includes('删除'))).toBe(false)
    expect(buttonTexts.some((text) => text.includes('新建'))).toBe(false)
  })

  it('「管理」按钮：deepagents 引擎行跳转 /agent', async () => {
    const wrapper = mountPage()
    await flushPromises()

    const button = findManageButton(wrapper, 0)
    expect(button.attributes('disabled')).toBeUndefined()
    await button.trigger('click')

    expect(pushMock).toHaveBeenCalledWith('/agent')
  })

  it('workflow管理进入绑定图，并保留App自己的pin', async () => {
    const wrapper = mountPage()
    await flushPromises()
    const button = findManageButton(wrapper, 2)
    expect(button.attributes('disabled')).toBeUndefined()
    await button.trigger('click')
    expect(pushMock).toHaveBeenCalledWith({ name:'workflow-design',params:{workflowId:'flow-runner-wf'} })
    expect(wrapper.findAllComponents(AgentAppCard)[2]!.text()).toContain('工作流 pin v1')
  })

  it('刷新按钮：重新拉取全量并更新统计', async () => {
    const wrapper = mountPage()
    await flushPromises()
    expect(apiMock.listAgentApps).toHaveBeenCalledTimes(1)

    // 模拟后端新增一条草稿后刷新
    apiMock.listAgentApps.mockResolvedValueOnce([
      ...ROWS.map((row) => ({ ...row })),
      { ...ROWS[1], id: 4, name: 'new-draft', status: 'draft' as const },
    ])
    await findButton(wrapper, '刷新').trigger('click')
    await flushPromises()

    expect(apiMock.listAgentApps).toHaveBeenCalledTimes(2)
    const cards = wrapper.findAll('.overview-stats__card')
    expect(cards[0].text()).toContain('4')
    expect(cards[2].text()).toContain('2')
  })
})

it('keeps all25 rows and full statistics in the full-array overview', async () => {
  apiMock.listAgentApps.mockResolvedValueOnce(Array.from({ length: 25 }, (_, index) => ({ ...ROWS[0]!, id: index + 1, name: `app-${index}`, status: index < 20 ? 'published' : 'draft' })))
  const wrapper = mountPage()
  await flushPromises()
  expect(wrapper.findAllComponents(AgentAppCard)).toHaveLength(25)
  const values = wrapper.findAll('.overview-stats__value').map(item => item.text())
  expect(values).toEqual(['25', '20', '5'])
  expect(wrapper.find('el-pagination-stub').exists()).toBe(false)
  expect(apiMock.listAgentApps).toHaveBeenCalledTimes(1)
  wrapper.unmount()
})

it.each(['success', 'failure'] as const)('does not let an older read overwrite statistics after a newer %s', async outcome => {
  let resolveA!: (rows: AgentAppRow[]) => void
  let resolveB!: (rows: AgentAppRow[]) => void
  let rejectB!: (error: Error) => void
  apiMock.listAgentApps
    .mockResolvedValueOnce([{ ...ROWS[0]!, status: 'published' }])
    .mockImplementationOnce(() => new Promise<AgentAppRow[]>(resolve => { resolveA = resolve }))
    .mockImplementationOnce(() => new Promise<AgentAppRow[]>((resolve, reject) => { resolveB = resolve; rejectB = reject }))
  const wrapper = mountPage()
  await flushPromises()
  await findButton(wrapper, '刷新').trigger('click')
  await findButton(wrapper, '刷新').trigger('click')
  await flushPromises()
  if (outcome === 'success') resolveB([{ ...ROWS[0]!, id: 777, name: 'new-b', status: 'published' }])
  else rejectB(new Error('new failure'))
  await flushPromises()
  const acceptedRows = wrapper.findAllComponents(AgentAppCard).map(card => card.props('app'))
  expect(wrapper.findAll('.overview-stats__value').map(item => item.text())).toEqual(['1', '1', '0'])
  resolveA([{ ...ROWS[0]!, status: 'draft' }, { ...ROWS[1]!, status: 'draft' }])
  await flushPromises()
  expect(wrapper.findAllComponents(AgentAppCard).map(card => card.props('app'))).toEqual(acceptedRows)
  expect(wrapper.findAll('.overview-stats__value').map(item => item.text())).toEqual(['1', '1', '0'])
  wrapper.unmount()
})

it('filters full rows locally while preserving full statistics and the filter on refresh', async () => {
  const wrapper = mountPage()
  await flushPromises()
  expect(wrapper.find('input[placeholder="搜索应用名称、ID 或绑定工作流"]').exists()).toBe(true)
  await wrapper.get('input[placeholder="搜索应用名称、ID 或绑定工作流"]').setValue('flow-runner')
  expect(wrapper.findAllComponents(AgentAppCard)).toHaveLength(1)
  expect(wrapper.findAll('.overview-stats__value').map(item => item.text())).toEqual(['3','2','1'])
  expect(apiMock.listAgentApps).toHaveBeenCalledTimes(1)
  await findButton(wrapper, '刷新').trigger('click')
  await flushPromises()
  expect(wrapper.get('input').element).toHaveProperty('value','flow-runner')
  expect(wrapper.findAllComponents(AgentAppCard)).toHaveLength(1)
  expect(apiMock.listAgentApps).toHaveBeenCalledTimes(2)
  expect(workflowMock.listWorkflows).toHaveBeenCalledTimes(2)
  wrapper.unmount()
})
it('keeps deepagents navigation available when workflow lookup fails and retries the directory separately', async () => {
  workflowMock.listWorkflows.mockRejectedValueOnce(new Error('lookup offline'))
  const wrapper = mountPage()
  await flushPromises()
  expect(findManageButton(wrapper, 0).attributes('disabled')).toBeUndefined()
  expect(findManageButton(wrapper, 2).attributes('disabled')).toBeDefined()
  expect(wrapper.text()).toContain('读取失败')
  expect(wrapper.text()).not.toContain('工作流不存在')
  expect(wrapper.findAll('button').some(item => item.text() === '重新核对绑定')).toBe(true)
  await findButton(wrapper, '重新核对绑定').trigger('click')
  await flushPromises()
  expect(findManageButton(wrapper, 2).attributes('disabled')).toBeUndefined()
  expect(workflowMock.listWorkflows).toHaveBeenCalledTimes(2)
  expect(apiMock.listAgentApps).toHaveBeenCalledTimes(1)
  wrapper.unmount()
})

it('uses placeholders until the first successful read, including after failure, and accepts a real empty result', async () => {
  let rejectInitial!: (error: Error) => void
  apiMock.listAgentApps.mockImplementationOnce(() => new Promise<AgentAppRow[]>((_, reject) => { rejectInitial = reject }))
  const wrapper = mountPage()
  await flushPromises()
  const values = () => wrapper.findAll('.overview-stats__value').map(item => item.text())
  const statistics = () => wrapper.get('[aria-label="应用统计"]')
  expect(values()).toEqual(['—', '—', '—'])
  expect(statistics().attributes('aria-busy')).toBe('true')
  expect(statistics().get('[role=status]').text()).toContain('统计加载中')
  rejectInitial(new Error('offline'))
  await flushPromises()
  expect(values()).toEqual(['—', '—', '—'])
  expect(statistics().get('[role=status]').text()).toContain('统计尚未加载成功')
  apiMock.listAgentApps.mockResolvedValueOnce([])
  await findButton(wrapper, '刷新').trigger('click')
  await flushPromises()
  expect(values()).toEqual(['0', '0', '0'])
  expect(statistics().find('[role=status]').exists()).toBe(false)
  expect(statistics().attributes('aria-busy')).toBe('false')
  wrapper.unmount()
})

it('labels retained statistics independently when filtered cards have no matches and refresh fails', async () => {
  const wrapper = mountPage()
  await flushPromises()
  await wrapper.get('input[placeholder="搜索应用名称、ID 或绑定工作流"]').setValue('no-match')
  expect(wrapper.findAllComponents(AgentAppCard)).toHaveLength(0)
  let rejectRefresh!: (error: Error) => void
  apiMock.listAgentApps.mockImplementationOnce(() => new Promise<AgentAppRow[]>((_, reject) => { rejectRefresh = reject }))
  await findButton(wrapper, '刷新').trigger('click')
  await flushPromises()
  const statistics = () => wrapper.get('[aria-label="应用统计"]')
  expect(statistics().get('[role=status]').text()).toContain('上次成功统计')
  expect(statistics().attributes('aria-busy')).toBe('true')
  rejectRefresh(new Error('offline'))
  await flushPromises()
  expect(statistics().get('[role=status]').text()).toContain('统计刷新失败，显示上次成功统计')
  expect(wrapper.findAll('.overview-stats__value').map(item => item.text())).toEqual(['3', '2', '1'])
  expect(wrapper.get('input').element).toHaveProperty('value', 'no-match')
  apiMock.listAgentApps.mockResolvedValueOnce([{ ...ROWS[1]!, name: 'new-result' }])
  await findButton(wrapper, '刷新').trigger('click')
  await flushPromises()
  expect(statistics().find('[role=status]').exists()).toBe(false)
  expect(wrapper.findAll('.overview-stats__value').map(item => item.text())).toEqual(['1', '0', '1'])
  expect(wrapper.findAllComponents(AgentAppCard)).toHaveLength(0)
  wrapper.unmount()
})
