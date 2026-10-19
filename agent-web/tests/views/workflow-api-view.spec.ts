// @vitest-environment happy-dom
/**
 * WorkflowApiView「访问 API」页测试：
 * - mock `@/api/workflow` 的 getWorkflow（共享页壳由 App 集成测试覆盖）；
 * - 真实 RouterLink + memory router 提供 route.params.workflowId；
 * - 断言 task / chat 两种口径、输入契约示例与读取失败降级。
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { RouterLink, createMemoryHistory, createRouter } from 'vue-router'

import WorkflowApiView from '@/views/workflow/WorkflowApiView.vue'
import type { WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import type { WorkflowSummary } from '@/api/workflow'

const { apiMock } = vi.hoisted(() => ({ apiMock: { getWorkflow: vi.fn(), listWorkflows: vi.fn() } }))
vi.mock('@/api/workflow', () => apiMock)

function definition(overrides: Partial<WorkflowDefinitionV2DTO> = {}): WorkflowDefinitionV2DTO {
  return {
    schema_version: '2', workflow_id: 'rich', kind: 'task', name: 'Rich', description: 'desc',
    status: 'published', version: 7, entry_point: 'fetch',
    inputs: [{ key: 'query', type: 'str', required: true, default: null, description: '检索词' }],
    outputs: [], features: { memory: { enabled: false, strategy: 'window', window: 3 }, streaming: true, timeout: 30, allow_private_networks: false },
    config: {}, secrets: {}, state: {}, max_cycles: 8, nodes: [], edges: [], ui_layout: { nodes: {} },
    ...overrides,
  }
}

enableAutoUnmount(afterEach)
const copy = vi.fn()

const SUMMARY: WorkflowSummary = { workflow_id: 'rich', name: 'Rich 巡检', kind: 'task', node_count: 1, entry_point: 'fetch', status: 'published', version: 7 }

async function mountView(workflowId = 'rich') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/workflow', name: 'workflow', component: { template: '<div />' } },
      { path: '/workflow/:workflowId/:section', name: 'workflow-section', component: { template: '<div />' } },
    ],
  })
  await router.push(`/workflow/${workflowId}/api`)
  await router.isReady()
  const wrapper = mount(WorkflowApiView, {
    global: { plugins: [router], stubs: { 'router-link': RouterLink } },
  })
  await flushPromises()
  return wrapper
}

/** 模板插值会留下多余空白，断言前统一归一化。 */
function flatText(wrapper: VueWrapper, selector?: string): string {
  const target = selector ? wrapper.get(selector) : wrapper
  return target.text().replace(/\s+/g, ' ')
}

beforeEach(() => {
  vi.clearAllMocks()
  copy.mockReset().mockResolvedValue(undefined)
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: copy } })
  apiMock.getWorkflow.mockResolvedValue(definition())
  apiMock.listWorkflows.mockResolvedValue([{ ...SUMMARY }])
})

describe('WorkflowApiView 展示', () => {
  it('挂载即读定义（json），并展示定义状态', async () => {
    const wrapper = await mountView()

    expect(apiMock.getWorkflow).toHaveBeenCalledWith('rich', 'json', expect.any(AbortSignal))
    expect(wrapper.find('[data-testid="workflow-api-view"]').exists()).toBe(true)
    expect(flatText(wrapper)).toContain('rich · 已发布 · v7 · 入口 fetch')
  })

  it('task 型 → 同步 / 流式 / 发布三段 curl，且不含 chat 说明', async () => {
    const wrapper = await mountView()

    expect(wrapper.get('[data-testid="api-curl-task"]').text()).toContain('POST "$BASE_URL/api/v1/workflows/rich/tasks"')
    expect(wrapper.get('[data-testid="api-curl-stream"]').text()).toContain('POST "$BASE_URL/api/v1/workflows/rich/tasks/stream"')
    expect(wrapper.get('[data-testid="api-curl-publish"]').text()).toContain('POST "$BASE_URL/api/v1/workflows/rich/publish"')
    expect(wrapper.find('[data-testid="api-chat-note"]').exists()).toBe(false)
  })

  it('chat 型 → 只给发布 curl 并说明 task 端点返回 409', async () => {
    apiMock.getWorkflow.mockResolvedValue(definition({ kind: 'chat' }))
    const wrapper = await mountView()

    expect(wrapper.get('[data-testid="api-chat-note"]').text()).toContain('409')
    expect(wrapper.get('[data-testid="api-curl-publish"]').text()).toContain('/publish')
    expect(wrapper.find('[data-testid="api-curl-task"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="api-curl-stream"]').exists()).toBe(false)
  })

  it('输入契约按字段类型生成示例载荷', async () => {
    apiMock.getWorkflow.mockResolvedValue(definition({
      inputs: [
        { key: 'query', type: 'str', required: true, default: null, description: '检索词' },
        { key: 'top_k', type: 'int', required: false, default: 3, description: '' },
        { key: 'filter', type: 'object', required: false, default: null, description: '' },
      ],
    }))
    const wrapper = await mountView()

    expect(flatText(wrapper, '[data-testid="api-inputs"]')).toContain('query · str · 必填 · 检索词')
    expect(flatText(wrapper, '[data-testid="api-inputs"]')).toContain('top_k · int · 可选')
    expect(wrapper.get('[data-testid="api-curl-task"]').text()).toContain('{"query":"示例文本","top_k":1,"filter":{}}')
  })

  it('无输入声明 → 提示 POST 空对象，示例载荷为 {}', async () => {
    apiMock.getWorkflow.mockResolvedValue(definition({ inputs: [] }))
    const wrapper = await mountView()

    expect(wrapper.text()).toContain('该工作流未声明输入')
    expect(wrapper.get('[data-testid="api-curl-task"]').text()).toContain("-d '{}'")
    expect(wrapper.find('[data-testid="api-inputs"]').exists()).toBe(false)
  })

  it('草稿态显示「草稿 · v{version}」', async () => {
    apiMock.getWorkflow.mockResolvedValue(definition({ status: 'draft', version: 2 }))
    const wrapper = await mountView()

    expect(wrapper.text()).toContain('草稿 · v2')
  })
})

describe('WorkflowApiView 降级与重读', () => {
  it('读取失败 → 错误提示，不渲染任何 curl', async () => {
    apiMock.getWorkflow.mockRejectedValue(new Error('server unavailable'))
    const wrapper = await mountView()

    expect(wrapper.get('[data-testid="api-error"]').text()).toContain('定义读取失败')
    expect(wrapper.find('[data-testid="api-curl-task"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="api-curl-publish"]').exists()).toBe(false)
  })

  it('yaml 响应（无 v2 结构）→ 不生成示例', async () => {
    apiMock.getWorkflow.mockResolvedValue({ yaml_text: 'schema_version: "2"\n' })
    const wrapper = await mountView()

    expect(wrapper.find('[data-testid="api-curl-task"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="api-inputs"]').exists()).toBe(false)
  })

  it('「重新读取」再次调用 getWorkflow 并恢复展示', async () => {
    apiMock.getWorkflow.mockRejectedValueOnce(new Error('server unavailable'))
    const wrapper = await mountView()
    expect(wrapper.find('[data-testid="api-error"]').exists()).toBe(true)

    await wrapper.get('[data-testid="api-reload"]').trigger('click')
    await flushPromises()

    expect(apiMock.getWorkflow).toHaveBeenCalledTimes(2)
    expect(apiMock.getWorkflow).toHaveBeenLastCalledWith('rich', 'json', expect.any(AbortSignal))
    expect(wrapper.find('[data-testid="api-error"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="api-curl-task"]').exists()).toBe(true)
  })
})

it('copies exactly the visible placeholder example and gives a manual fallback on failure', async () => {
  const w = await mountView()
  const text = w.get('[data-testid="api-curl-task"]').text()
  await w.get('[data-testid="api-copy-task"]').trigger('click'); await flushPromises()
  expect(copy).toHaveBeenLastCalledWith(text)
  expect(text).toContain('$TOKEN'); expect(text).toContain('$BASE_URL')
  expect(w.get('[data-testid="api-copy-status"]').text()).toContain('已复制')
  copy.mockRejectedValueOnce(new Error('clipboard unavailable'))
  await w.get('[data-testid="api-copy-stream"]').trigger('click'); await flushPromises()
  expect(w.get('[data-testid="api-copy-status"]').text()).toContain('手动')
  expect(w.find('[data-testid="api-curl-stream"]').exists()).toBe(true)
  expect(apiMock.getWorkflow).toHaveBeenCalledTimes(1)
})
it('does not show a previous copy result after switching workflow and aborts old reads', async () => {
  const w = await mountView()
  let finish!: () => void
  copy.mockReturnValueOnce(new Promise<void>(resolve => { finish = resolve }))
  await w.get('[data-testid="api-copy-task"]').trigger('click')
  apiMock.getWorkflow.mockResolvedValueOnce(definition({ workflow_id: 'B', version: 8 }))
  await w.vm.$router.push('/workflow/B/api'); await flushPromises()
  finish(); await flushPromises()
  expect(w.get('[data-testid="api-curl-task"]').text()).toContain('/workflows/B/tasks')
  expect(w.find('[data-testid="api-copy-status"]').exists()).toBe(false)
  const first = apiMock.getWorkflow.mock.calls[0]![2] as AbortSignal
  expect(first.aborted).toBe(true)
  const current = apiMock.getWorkflow.mock.calls[1]![2] as AbortSignal
  w.unmount(); expect(current.aborted).toBe(true)
})
it('hides uncertain examples when a reload of the same workflow fails', async () => {
  const w = await mountView()
  apiMock.getWorkflow.mockRejectedValueOnce(new Error('503'))
  await w.get('[data-testid="api-reload"]').trigger('click'); await flushPromises()
  expect(w.find('[data-testid="api-error"]').exists()).toBe(true)
  expect(w.find('[data-testid="api-curl-task"]').exists()).toBe(false)
  expect(w.find('[data-testid="api-copy-task"]').exists()).toBe(false)
})
