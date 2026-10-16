// @vitest-environment happy-dom
import { beforeEach, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import descriptors from '../fixtures/node-descriptors.json'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('vue-router', () => ({ useRoute: () => ({ name: 'workflow-design', params: { workflowId: 'rich' } }), useRouter: () => ({}), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: { confirm: vi.fn() } }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: { template: '<div tabindex="0" data-testid="history-canvas" />' } }))
beforeEach(() => { vi.resetAllMocks(); api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow)); api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true }); api.listNodeDescriptors.mockResolvedValue(descriptors) })
it.each(['MacIntel', 'Linux x86_64'])('uses platform history keys and preserves native text undo on %s', async platform => {
  vi.spyOn(window.navigator, 'platform', 'get').mockReturnValue(platform)
  const w = mount(WorkflowDesignerView, { attachTo: document.body }); await flushPromises()
  const raw = w.get('[data-testid="workflow-json"]')
  await raw.setValue(JSON.stringify({ ...richWorkflow, name: 'Changed' }))
  const canvas = w.get('[data-testid="history-canvas"]')
  const keys = platform === 'MacIntel' ? { metaKey: true } : { ctrlKey: true }
  await canvas.trigger('keydown', { key: 'z', ...keys }); await flushPromises()
  expect(JSON.parse((raw.element as HTMLTextAreaElement).value).name).toBe('Rich')
  await canvas.trigger('keydown', { key: 'z', shiftKey: true, ...keys }); await flushPromises()
  expect(JSON.parse((raw.element as HTMLTextAreaElement).value).name).toBe('Changed')
  const native = new KeyboardEvent('keydown', { key: 'z', ...keys, bubbles: true, cancelable: true })
  raw.element.dispatchEvent(native); await flushPromises()
  expect(native.defaultPrevented).toBe(false)
  expect(JSON.parse((raw.element as HTMLTextAreaElement).value).name).toBe('Changed')
  await canvas.trigger('keydown', { key: 'z', isComposing: true, ...keys })
  expect(JSON.parse((raw.element as HTMLTextAreaElement).value).name).toBe('Changed')
  const composing = new Event('compositionstart', { bubbles: true })
  raw.element.dispatchEvent(composing); await flushPromises()
  expect(w.get('[data-testid="editor-undo"]').attributes('disabled')).toBeDefined()
  raw.element.dispatchEvent(new Event('compositionend', { bubbles: true })); await flushPromises()
  await w.get('[data-testid="editor-undo"]').trigger('click')
  expect(JSON.parse((raw.element as HTMLTextAreaElement).value).name).toBe('Rich')
  w.unmount(); vi.restoreAllMocks()
})
