// @vitest-environment happy-dom
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import Designer from '@/views/workflow/WorkflowDesignerView.vue'
import Workspace from '@/views/workflow/WorkflowWorkspace.vue'
import Canvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import descriptors from '../fixtures/node-descriptors.json'
const owner = vi.hoisted(() => ({ current: null as ReturnType<typeof import('@/composables/useWorkflowDesignerV2').useWorkflowDesignerV2> | null }))
vi.mock('@/composables/useWorkflowDesignerV2', async original => { const real = await original<typeof import('@/composables/useWorkflowDesignerV2')>(); return { ...real, useWorkflowDesignerV2: () => (owner.current = real.useWorkflowDesignerV2()) } })
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), getWorkflowCatalog: vi.fn(), listWorkflowVersions: vi.fn(), listNodeDescriptors: vi.fn(), saveWorkflow: vi.fn(), validateWorkflow: vi.fn(), streamTask: vi.fn(), getWorkflowRun: vi.fn(), getWorkflowRunTree: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('element-plus', () => ({ ElMessage: Object.assign(vi.fn(), { warning: vi.fn() }), ElMessageBox: { confirm: vi.fn() } }))
vi.mock('vue-router', async () => { const { reactive } = await import('vue'); const route = reactive({ name: 'workflow-design', params: { workflowId: 'rich' }, query: {} }); return { useRoute: () => route, useRouter: () => ({ replace: vi.fn() }), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() } })
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: { methods: { focusNode: vi.fn() }, props: ['nodes', 'edges'], template: '<div><slot name="branches" /></div>' } }))
let w: VueWrapper
beforeEach(() => { vi.clearAllMocks(); api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow)); api.listNodeDescriptors.mockResolvedValue(descriptors); api.getWorkflowCatalog.mockResolvedValue({ input: [{ path: ['input', 'query'], type: 'object', description: '' }], sys: [], config: [], state: [], nodes: {} }) })
afterEach(() => { w?.unmount() })
async function render() { w = mount(Designer, { global: { stubs: { ElDialog: { template: '<section><slot /><slot name="footer" /></section>' } } } }); await flushPromises(); return w }
it('opens a right-side summary without changing DSL, undo or saved metadata', async () => {
  api.listWorkflowVersions.mockResolvedValue({ items: [{ version: 6, kind: 'task', status: 'published', created_at: 'today', comment: 'old' }], total: 1, page: 1, pageSize: 20 })
  await render(); const before = JSON.stringify(owner.current!.definition.value)
  await w.get('[data-testid="version-history"]').trigger('click'); await flushPromises()
  expect(w.getComponent(Workspace).props('rightTitle')).toBe('版本摘要')
  expect(w.get('[data-testid="version-summary-panel"]').isVisible()).toBe(true)
  expect(w.get('[data-testid="version-summary-panel"]').text()).toContain('已保存版本 v7')
  expect(JSON.stringify(owner.current!.definition.value)).toBe(before); expect(owner.current!.canUndo.value).toBe(false)
  expect(api.saveWorkflow).not.toHaveBeenCalled(); expect(api.streamTask).not.toHaveBeenCalled()
  await w.get('[data-testid="version-history"]').trigger('click'); await flushPromises()
  expect(w.getComponent(Workspace).props('rightOpen')).toBe(false); expect(api.listWorkflowVersions).toHaveBeenCalledTimes(1)
})
it('requires explicit draft disposition before replacing the edge inspector with versions', async () => {
  await render(); w.getComponent(Canvas).vm.$emit('select-edge', 'v2-edge-0'); await flushPromises()
  await w.get('[data-testid="edge-label"]').setValue('pending')
  await w.get('[data-testid="version-history"]').trigger('click'); await flushPromises()
  expect(w.find('[data-testid="inspector-draft-decision"]').exists()).toBe(true)
  await w.get('[data-testid="inspector-continue"]').trigger('click'); await flushPromises()
  expect((w.get('[data-testid="edge-label"]').element as HTMLInputElement).value).toBe('pending')
  expect(api.listWorkflowVersions).not.toHaveBeenCalled(); expect(api.saveWorkflow).not.toHaveBeenCalled()
})
