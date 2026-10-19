// @vitest-environment happy-dom
import descriptorsFixture from './fixtures/node-descriptors.json'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { Component } from 'vue'
import { richWorkflow } from './fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'

const api = vi.hoisted(() => ({ listNodeDescriptors: vi.fn(), getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), publishWorkflow: vi.fn(), listWorkflowVersions: vi.fn(), listPublishedAgentApps: vi.fn() }))
const route = vi.hoisted(() => ({ name: 'workflow-design', params: { workflowId: 'rich' }, query: {} as Record<string, string> }))
const nav = vi.hoisted(() => ({ replace: vi.fn(), guard: null as null | (() => Promise<boolean>) }))
const box = vi.hoisted(() => ({ confirm: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('@/api/agentapps', () => ({ listPublishedAgentApps: api.listPublishedAgentApps }))
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ replace: nav.replace }), onBeforeRouteLeave: (guard: () => Promise<boolean>) => { nav.guard = guard }, onBeforeRouteUpdate: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: box }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: { props: ['nodes', 'edges', 'readonly'], template: '<div />' } }))

beforeEach(() => {
  vi.clearAllMocks()
  api.listNodeDescriptors.mockResolvedValue(structuredClone(descriptorsFixture))
  api.listPublishedAgentApps.mockResolvedValue([])
  api.listWorkflowVersions.mockResolvedValue({ items: [{ version: 7, kind: 'task', status: 'published', created_at: 'now', comment: 'release' }], total: 1, page: 1, pageSize: 20 })
  route.name = 'workflow-design'
  route.params = { workflowId: 'rich' }
  route.query = {}
  api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow))
  api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true })
  api.validateWorkflow.mockResolvedValue({ definition: cloneWorkflow(richWorkflow), catalog: { sys: [], input: [], config: [], state: [], nodes: {} }, warnings: [] })
  api.saveWorkflow.mockResolvedValue({ ...cloneWorkflow(richWorkflow), version: 8 })
})

function mountView() { return mount(WorkflowDesignerView as Component) }
async function editDescription(wrapper: ReturnType<typeof mountView>) {
  await wrapper.find('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...richWorkflow, description: 'unsaved' }))
}

describe('WorkflowDesignerView v2 save safety', () => {
  it('previews before PUT and clears dirty state using the authoritative version', async () => {
    const wrapper = mountView()
    await flushPromises()
    await editDescription(wrapper)
    expect(wrapper.text()).toContain('未保存')
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(api.validateWorkflow.mock.invocationCallOrder[0]).toBeLessThan(api.saveWorkflow.mock.invocationCallOrder[0])
    expect(api.saveWorkflow).toHaveBeenCalledWith('rich', expect.objectContaining({ description: 'unsaved' }))
    expect(JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).version).toBe(8)
    expect(wrapper.text()).not.toContain('未保存')
  })

  it('invalid JSON disables save and warns before unload', async () => {
    const wrapper = mountView()
    await flushPromises()
    await wrapper.find('[data-testid="workflow-json"]').setValue('{ invalid')
    expect(wrapper.find('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('[data-testid="field-errors"]').text()).toContain('JSON 解析失败')
    const event = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(event)
    expect(event.defaultPrevented).toBe(true)
    expect(api.saveWorkflow).not.toHaveBeenCalled()
  })

  it.each(['validate', 'save'] as const)('keeps edited JSON and shows %s issues', async (step) => {
    const issue = { field: 'nodes/0/config/extra', code: 'NODE_POLICY_INVALID', message: '配置无效' }
    api[step === 'validate' ? 'validateWorkflow' : 'saveWorkflow'].mockRejectedValueOnce({ response: { status: 422, data: { data: { metadata: { issues: [issue] } } } } })
    const wrapper = mountView()
    await flushPromises()
    await editDescription(wrapper)
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="field-errors"]').text()).toContain(issue.field)
    expect((wrapper.find('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).toContain('unsaved')
    expect(wrapper.text()).toContain('未保存')
  })

  it('keeps edits and shows a safe error after a 403 response', async () => {
    api.validateWorkflow.mockRejectedValueOnce({ response: { status: 403, data: { message: 'forbidden' } } })
    const wrapper = mountView()
    await flushPromises()
    await editDescription(wrapper)
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="field-errors"]').text()).toContain('请求失败')
    expect(wrapper.text()).toContain('未保存')
    expect(api.saveWorkflow).not.toHaveBeenCalled()
  })

  it('asks before leaving a dirty page and respects cancellation', async () => {
    const wrapper = mountView()
    await flushPromises()
    await editDescription(wrapper)
    box.confirm.mockRejectedValueOnce('cancel')
    expect(await nav.guard!()).toBe(false)
    box.confirm.mockResolvedValueOnce('confirm')
    expect(await nav.guard!()).toBe(true)
  })

  it('leaves a clean page without confirmation', async () => {
    mountView()
    await flushPromises()
    expect(await nav.guard!()).toBe(true)
    expect(box.confirm).not.toHaveBeenCalled()
  })

  it('navigates a new workflow only after its authoritative save succeeds', async () => {
    route.name = 'workflow-new-design'
    route.params = {} as { workflowId: string }
    api.saveWorkflow.mockResolvedValueOnce({ ...cloneWorkflow(richWorkflow), workflow_id: 'new_flow', status: 'draft', version: 2 })
    const wrapper = mountView()
    await flushPromises()
    await wrapper.find('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...richWorkflow, workflow_id: 'new_flow' }))
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(nav.replace).toHaveBeenCalledWith({ name: 'workflow-design', params: { workflowId: 'new_flow' } })
  })
})


it('publishes, saves a new draft, and republishes using server versions without losing edits', async () => {
  api.getWorkflow.mockResolvedValueOnce({ ...cloneWorkflow(richWorkflow), status: 'draft' })
  api.publishWorkflow.mockResolvedValue({ version: 8, published_at: 'now' })
  const wrapper = mountView()
  await flushPromises()
  api.getWorkflow.mockResolvedValueOnce({ ...cloneWorkflow(richWorkflow), version: 8, status: 'published' })
  await wrapper.get('[data-testid="publish-workflow"]').trigger('click')
  await flushPromises()
  expect(JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)).toMatchObject({status: 'published', version: 8})
  await editDescription(wrapper)
  expect(wrapper.get('[data-testid="publish-workflow"]').attributes('disabled')).toBeDefined()
  api.saveWorkflow.mockResolvedValueOnce({ ...cloneWorkflow(richWorkflow), description: 'unsaved', version: 9, status: 'draft' })
  await wrapper.get('[data-testid="save-button"]').trigger('click')
  await flushPromises()
  expect(JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)).toMatchObject({status: 'draft', version: 9})
  api.publishWorkflow.mockResolvedValueOnce({ version: 10, published_at: 'later' })
  api.getWorkflow.mockResolvedValueOnce({ ...cloneWorkflow(richWorkflow), description: 'unsaved', version: 10, status: 'published' })
  await wrapper.get('[data-testid="publish-workflow"]').trigger('click')
  await flushPromises()
  expect(JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)).toMatchObject({status: 'published', version: 10})
  expect((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).toContain('unsaved')
})


it.each([false, true])('keeps publication notice and open history after designer authority reload (no_change=%s)', async noChange => {
  const wrapper = mountView()
  await flushPromises()
  await wrapper.get('[data-testid="version-history"]').trigger('click')
  await flushPromises()
  expect(wrapper.get('[data-testid="version-summary-panel"]').text()).toContain('release')
  const version = noChange ? 7 : 8
  api.publishWorkflow.mockResolvedValueOnce({ version, published_at: 'publication-time', no_change: noChange })
  api.getWorkflow.mockResolvedValueOnce({ ...cloneWorkflow(richWorkflow), version, status: 'published' })
  await wrapper.get('[data-testid="publish-workflow"]').trigger('click')
  await flushPromises()
  expect(api.getWorkflow).toHaveBeenCalledTimes(2)
  expect(wrapper.get('[role="status"]').text()).toContain(noChange ? '无变更，仍为 v7' : '已发布 v8')
  expect(wrapper.get('[role="status"]').text()).toContain('publication-time')
  expect(wrapper.get('[data-testid="version-summary-panel"]').text()).toContain('release')
  expect(api.listWorkflowVersions).toHaveBeenCalledTimes(2)
})

it('does not refetch chat Apps for parent description edits but refreshes on actual identity changes', async () => {
  const chat = { ...cloneWorkflow(richWorkflow), kind: 'chat' as const, inputs: [] }
  api.getWorkflow.mockResolvedValueOnce(chat)
  const wrapper = mountView()
  await flushPromises()
  expect(api.listPublishedAgentApps).toHaveBeenCalledTimes(1)
  await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...chat, description: 'first edit' }))
  await flushPromises()
  await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...chat, description: 'second edit' }))
  await flushPromises()
  expect(api.listPublishedAgentApps).toHaveBeenCalledTimes(1)
  await wrapper.get('[data-testid="version-history"]').trigger('click')
  await flushPromises()
  await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...chat, workflow_id: 'another_chat' }))
  await flushPromises()
  expect(api.listPublishedAgentApps).toHaveBeenCalledTimes(2)
  expect(wrapper.get('[data-testid="workspace-right"]').attributes('aria-hidden')).toBe('true')
  expect(wrapper.get('[data-testid="workspace-right"]').attributes('inert')).toBeDefined()
  expect(api.listWorkflowVersions.mock.calls[0]![3].aborted).toBe(true)
  await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...chat, workflow_id: 'another_chat', kind: 'task' }))
  await flushPromises()
  expect(api.listPublishedAgentApps).toHaveBeenCalledTimes(2)
  expect(wrapper.find('[aria-label="已发布 chat App"]').exists()).toBe(false)
  await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...chat, workflow_id: 'another_chat' }))
  await flushPromises()
  expect(api.listPublishedAgentApps).toHaveBeenCalledTimes(3)
})
