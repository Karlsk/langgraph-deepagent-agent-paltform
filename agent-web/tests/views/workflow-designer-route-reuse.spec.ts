// @vitest-environment happy-dom
import descriptorsFixture from '../fixtures/node-descriptors.json'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'

const api = vi.hoisted(() => ({
  getWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn(), validateWorkflow: vi.fn(),
  saveWorkflow: vi.fn(), listWorkflows: vi.fn(), listWorkflowVersions: vi.fn(),
}))
const confirm = vi.hoisted(() => vi.fn())
vi.mock('@/api/workflow', () => api)
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: { confirm } }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: {
  props: ['nodes', 'edges', 'readonly'],
  template: '<div data-testid="canvas"></div>',
} }))

function workflow(id: string) { return { ...cloneWorkflow(richWorkflow), workflow_id: id } }
function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>(done => { resolve = done })
  return { promise, resolve }
}
async function mountAt(path: string) {
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/workflow/new/design', name: 'workflow-new-design', component: WorkflowDesignerView },
    { path: '/workflow/:workflowId/design', name: 'workflow-design', component: WorkflowDesignerView },
  ] })
  await router.push(path)
  await router.isReady()
  const wrapper = mount(RouterView, { global: { plugins: [router] } })
  await flushPromises()
  return { router, wrapper }
}

beforeEach(() => {
  vi.clearAllMocks()
  api.listNodeDescriptors.mockResolvedValue(structuredClone(descriptorsFixture))
  api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true })
  api.getWorkflow.mockImplementation(async (id: string) => workflow(id))
  api.validateWorkflow.mockImplementation(async ({ definition }: { definition: unknown }) => ({ definition, catalog: {}, warnings: [] }))
  api.saveWorkflow.mockImplementation(async (id: string) => ({ ...workflow(id), version: 8 }))
  api.listWorkflows.mockResolvedValue([])
  api.listWorkflowVersions.mockResolvedValue({ items: [], total: 0 })
})

describe('designer route reuse', () => {
  it('guards dirty A, then loads B in the reused editor and saves only B', async () => {
    const { router, wrapper } = await mountAt('/workflow/A/design')
    const firstElement = wrapper.findComponent(WorkflowDesignerView).element
    await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...workflow('A'), description: 'unsaved A' }))
    confirm.mockRejectedValueOnce('cancel')
    await router.push('/workflow/B/design').catch(() => undefined)
    expect(router.currentRoute.value.params.workflowId).toBe('A')
    confirm.mockResolvedValueOnce(undefined)
    await router.push('/workflow/B/design')
    await flushPromises()
    expect(wrapper.findComponent(WorkflowDesignerView).element).toBe(firstElement)
    expect((wrapper.get('[data-testid="workflow-id-input"]').element as HTMLInputElement).value).toBe('B')
    await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...workflow('B'), description: 'B edit' }))
    await wrapper.get('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(api.saveWorkflow).toHaveBeenCalledWith('B', expect.objectContaining({ workflow_id: 'B', description: 'B edit' }))
    expect(api.saveWorkflow).not.toHaveBeenCalledWith('A', expect.anything())
    wrapper.unmount()
  })

  it('prompts for dirty A before reuse and starts a blank new document after confirmation', async () => {
    const { router, wrapper } = await mountAt('/workflow/A/design')
    await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify({ ...workflow('A'), description: 'unsaved A' }))
    confirm.mockRejectedValueOnce('cancel')
    await router.push('/workflow/new/design').catch(() => undefined)
    await flushPromises()
    expect(router.currentRoute.value.params.workflowId).toBe('A')
    expect((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).toContain('unsaved A')
    confirm.mockResolvedValueOnce(undefined)
    await router.push('/workflow/new/design')
    await flushPromises()
    expect(wrapper.findComponent(WorkflowDesignerView).exists()).toBe(true)
    expect((wrapper.get('[data-testid="workflow-id-input"]').element as HTMLInputElement).value).toBe('')
    expect((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).not.toContain('unsaved A')
    expect(api.saveWorkflow).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it.each(['config', 'state'] as const)('discards invalid %s panel text only after confirming A to new', async (field) => {
    const { router, wrapper } = await mountAt('/workflow/A/design')
    const selector = `[data-testid="meta-${field}"]`
    await wrapper.get(selector).setValue('{invalid A')
    expect(wrapper.get(selector).element).toHaveProperty('value', '{invalid A')
    confirm.mockRejectedValueOnce('cancel')
    await router.push('/workflow/new/design').catch(() => undefined)
    await flushPromises()
    expect(router.currentRoute.value.params.workflowId).toBe('A')
    expect(wrapper.get(selector).element).toHaveProperty('value', '{invalid A')

    confirm.mockResolvedValueOnce(undefined)
    await router.push('/workflow/new/design')
    await flushPromises()
    expect(wrapper.get(selector).element).toHaveProperty('value', '{}')
    expect(wrapper.get('[data-testid="workflow-meta-v2"]').text()).not.toContain('必须是有效的 JSON 对象')
    expect(wrapper.get('[data-testid="workflow-meta-v2"]').text()).not.toContain('每个 State 声明必须是 JSON 对象')
    wrapper.unmount()
  })

  it('ignores a stale A load after navigating to B', async () => {
    const pendingA = deferred<ReturnType<typeof workflow>>()
    api.getWorkflow.mockImplementation((id: string) => id === 'A' ? pendingA.promise : Promise.resolve(workflow(id)))
    const { router, wrapper } = await mountAt('/workflow/A/design')
    await router.push('/workflow/B/design')
    await flushPromises()
    pendingA.resolve(workflow('A'))
    await flushPromises()
    expect((wrapper.get('[data-testid="workflow-id-input"]').element as HTMLInputElement).value).toBe('B')
    await wrapper.get('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    expect(api.saveWorkflow).toHaveBeenCalledWith('B', expect.objectContaining({ workflow_id: 'B' }))
    wrapper.unmount()
  })
})


it('route transition invalidates a pending node deletion confirmation', async () => {
  const pending = deferred<void>()
  confirm.mockReturnValueOnce(pending.promise)
  const { router, wrapper } = await mountAt('/workflow/A/design')
  wrapper.findComponent(WorkflowCanvas).vm.$emit('delete-nodes', ['body_a'])
  await flushPromises()
  await router.push('/workflow/B/design')
  await flushPromises()
  pending.resolve()
  await flushPromises()
  const document = JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
  expect(document.workflow_id).toBe('B')
  expect(document.nodes.map((node: { key: string }) => node.key)).toEqual(['fetch', 'loop_a', 'body_a'])
  wrapper.unmount()
})
