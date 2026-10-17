// @vitest-environment happy-dom
import descriptorsFixture from '../fixtures/node-descriptors.json'
import { beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'

const coordinator = vi.hoisted(() => ({ current: null as ReturnType<typeof import('@/composables/useWorkflowDesignerV2').useWorkflowDesignerV2> | null }))
vi.mock('@/composables/useWorkflowDesignerV2', async importOriginal => {
  const actual = await importOriginal<typeof import('@/composables/useWorkflowDesignerV2')>()
  return { ...actual, useWorkflowDesignerV2: () => { const state = actual.useWorkflowDesignerV2(); coordinator.current = state; return state } }
})
const api = vi.hoisted(() => ({
  getWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn(), validateWorkflow: vi.fn(),
  publishWorkflow: vi.fn(), saveWorkflow: vi.fn(), listWorkflows: vi.fn(), listWorkflowVersions: vi.fn(),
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
  const wrapper = mount(RouterView, { global: { plugins: [router], stubs: { ElDialog: { props: ['modelValue'], template: '<section v-if="modelValue"><slot /><slot name="footer" /></section>' } } } })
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


it('publication navigation releases busy ownership in the next document', async () => {
  const pending = deferred<any>(); api.publishWorkflow.mockReturnValueOnce(pending.promise)
  const { router, wrapper } = await mountAt('/workflow/A/design')
  await wrapper.get('[data-testid="publish-workflow"]').trigger('click'); await flushPromises()
  await router.push('/workflow/B/design'); await flushPromises()
  pending.resolve({ version: 8, no_change: false, published_at: 'now' }); await flushPromises()
  expect(coordinator.current!.definition.value!.workflow_id).toBe('B')
  expect(wrapper.get('[data-testid="save-button"]').attributes('disabled')).toBeUndefined()
  wrapper.unmount()
})
it('import originating in A cannot overwrite B after route reuse', async () => {
  const { router, wrapper } = await mountAt('/workflow/A/design')
  await wrapper.get('[data-testid="dsl-import-button"]').trigger('click'); await flushPromises()
  await wrapper.get('[data-testid="dsl-import-text"]').setValue(JSON.stringify({ ...workflow('A'), name: 'Old import' }))
  await router.push('/workflow/B/design'); await flushPromises()
  const confirmButton = wrapper.find('[data-testid="dsl-import-confirm"]')
  if (confirmButton.exists()) { await confirmButton.trigger('click'); await flushPromises() }
  expect(coordinator.current!.definition.value!.workflow_id).toBe('B')
  wrapper.unmount()
})
