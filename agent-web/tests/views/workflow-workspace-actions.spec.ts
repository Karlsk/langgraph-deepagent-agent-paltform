// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, h, Teleport } from 'vue'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import Designer from '@/views/workflow/WorkflowDesignerView.vue'
import Canvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import Workspace from '@/views/workflow/WorkflowWorkspace.vue'
import WorkflowSnippetDialog from '@/views/workflow/WorkflowSnippetDialog.vue'
import SecretsDialog from '@/views/workflow/WorkflowSecretsDialog.vue'
import AdvancedJsonDialog from '@/views/workflow/WorkflowAdvancedJsonDialog.vue'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import descriptors from '../fixtures/node-descriptors.json'
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), listNodeDescriptors: vi.fn(), publishWorkflow: vi.fn(), listWorkflowVersions: vi.fn() }))
const hooks = vi.hoisted(() => ({ leave: vi.fn(), update: vi.fn(), confirm: vi.fn(), replace: vi.fn() }))
const route = vi.hoisted(() => ({ name: 'workflow-design', params: { workflowId: 'rich' }, query: {} }))
vi.mock('@/api/workflow', () => api)
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ replace: hooks.replace }), onBeforeRouteLeave: hooks.leave, onBeforeRouteUpdate: hooks.update }))
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: { confirm: hooks.confirm } }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: { props: ['nodes', 'edges', 'readonly'], template: '<div data-testid="fake-canvas"><slot name="branches" /></div>' } }))
const Dialog = defineComponent({ inheritAttrs: false, props: ['modelValue'], emits: ['update:modelValue', 'closed'], setup(p, { slots, attrs }) { return () => h(Teleport, { to: 'body' }, h('section', { ...attrs, role: 'dialog', 'aria-hidden': !p.modelValue || undefined, style: { display: p.modelValue ? '' : 'none' } }, [slots.default?.(), slots.footer?.()])) } })
const wrappers: VueWrapper[] = []
beforeEach(() => { vi.clearAllMocks(); route.name = 'workflow-design'; route.params.workflowId = 'rich'; api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow)); api.listNodeDescriptors.mockResolvedValue(descriptors); api.validateWorkflow.mockImplementation(async ({ definition }) => ({ definition, catalog: {}, warnings: [] })); api.saveWorkflow.mockImplementation(async (_id, d) => ({ ...cloneWorkflow(d), version: 8 })); hooks.confirm.mockRejectedValue('cancel') })
afterEach(() => { wrappers.splice(0).forEach(w => w.unmount()); document.body.innerHTML = '' })
async function render() { const w = mount(Designer, { attachTo: document.body, global: { components: { ElDialog: Dialog } } }); wrappers.push(w); await flushPromises(); return w }
function editor(): HTMLTextAreaElement { return document.querySelector<HTMLTextAreaElement>('[data-testid="workflow-json"]')! }
async function typeJson(text: string) { editor().value = text; editor().dispatchEvent(new Event('input', { bubbles: true })); await flushPromises() }
it('moves full JSON behind the explicit advanced entry and retains invalid text and guards through close', async () => {
 const w = await render()
 expect(w.find('.designer-json-panel').exists()).toBe(false)
 await w.get('[data-testid="advanced-json-button"]').trigger('click'); await flushPromises()
 const dialog = document.querySelector<HTMLElement>('[data-testid="workflow-advanced-json-dialog"]')!
 expect(dialog.getAttribute('aria-hidden')).toBeNull()
 await typeJson('{"unfinished"')
 expect(w.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
 expect(w.getComponent(Canvas).props('readonly')).toBe(true)
 dialog.querySelector<HTMLButtonElement>('[data-testid="advanced-json-close"]')!.click(); await flushPromises()
 expect(dialog.getAttribute('aria-hidden')).toBe('true')
 expect(editor().value).toBe('{"unfinished"')
 expect(await hooks.leave.mock.calls[0]![0]()).toBe(false)
 await w.get('[data-testid="advanced-json-button"]').trigger('click'); await flushPromises()
 expect(editor().value).toBe('{"unfinished"')
 await typeJson(JSON.stringify({ ...cloneWorkflow(richWorkflow), description: 'repaired' }))
 expect(w.getComponent(Canvas).props('readonly')).toBe(false)
 await w.get('[data-testid="save-button"]').trigger('click'); await flushPromises()
 expect(api.saveWorkflow).toHaveBeenCalledWith('rich', expect.objectContaining({ description: 'repaired', ui_layout: richWorkflow.ui_layout }))
})
it('keeps document, dirty state and API calls unchanged when switching workspace panels', async () => {
 const w = await render(); const nodes = JSON.parse(JSON.stringify(w.getComponent(Canvas).props('nodes')))
 const state = w.get('[data-testid="designer-save-state"]').text()
 w.getComponent(Workspace).vm.$emit('update:rightOpen', false); await flushPromises()
 w.getComponent(Workspace).vm.$emit('update:rightOpen', true); await flushPromises()
 expect(w.getComponent(Canvas).props('nodes')).toEqual(nodes)
 expect(w.get('[data-testid="designer-save-state"]').text()).toBe(state)
 expect(api.saveWorkflow).not.toHaveBeenCalled(); expect(api.validateWorkflow).not.toHaveBeenCalled(); expect(api.publishWorkflow).not.toHaveBeenCalled()
})
it('shows a save failure while retaining editable input and changes to saved only on success', async () => {
 const w = await render(); api.saveWorkflow.mockRejectedValueOnce(new Error('fake save failure'))
 await w.get('[data-testid="advanced-json-button"]').trigger('click'); await typeJson(JSON.stringify({ ...richWorkflow, description: 'retry me' }))
 await w.get('[data-testid="save-button"]').trigger('click'); await flushPromises()
 expect(w.get('[data-testid="designer-save-state"]').text()).toContain('保存失败')
 expect(editor().value).toContain('retry me')
 await w.get('[data-testid="save-button"]').trigger('click'); await flushPromises()
 expect(w.get('[data-testid="designer-save-state"]').text()).toBe('已保存')
})
it('keeps IME and native text undo out of document history after Teleport', async () => {
 const w = await render(); await w.get('[data-testid="advanced-json-button"]').trigger('click'); await flushPromises()
 const original = JSON.parse(editor().value)
 editor().focus(); editor().dispatchEvent(new CompositionEvent('compositionstart', { bubbles: true }))
 const key = new KeyboardEvent('keydown', { key: 'z', ctrlKey: true, bubbles: true, cancelable: true, isComposing: true })
 editor().dispatchEvent(key); expect(key.defaultPrevented).toBe(false)
 editor().dispatchEvent(new CompositionEvent('compositionend', { bubbles: true }))
 expect(JSON.parse(editor().value)).toEqual(original)
})

it('captures a late teleported input before parsing and closes a now-stale snippet', async () => {
 const w = await render()
 await w.get('[data-testid="advanced-json-button"]').trigger('click'); await flushPromises()
 await w.get('[data-testid="snippet-paste-button"]').trigger('click'); await flushPromises()
 expect(w.findComponent(WorkflowSnippetDialog).exists()).toBe(true)
 await typeJson('{')
 expect(w.findComponent(WorkflowSnippetDialog).exists()).toBe(false)
 expect(w.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
})
it('restores a closed advanced dialog to its stable menu trigger instead of a hidden menu item', async () => {
 const w = await render(); const summary = w.get('details.designer-advanced > summary').element as HTMLElement
 await w.get('[data-testid="advanced-json-button"]').trigger('click'); await flushPromises()
 await typeJson('{'); editor().focus()
 document.querySelector<HTMLButtonElement>('[data-testid="advanced-json-close"]')!.click(); await flushPromises()
 const dialog = w.getComponent(AdvancedJsonDialog).getComponent(Dialog)
 dialog.vm.$emit('closed'); await flushPromises()
 expect(document.activeElement).toBe(summary)
})

it('closes the advanced menu and establishes the stable focus origin before opening an existing dialog', async () => {
 const w = await render(); const menu = w.get('details.designer-advanced').element as HTMLDetailsElement
 const summary = menu.querySelector('summary')!; const button = w.get('[data-testid="secrets-button"]').element as HTMLButtonElement
 const exposed = w.getComponent(SecretsDialog).vm.$.exposed as { open: () => void }
 const original = exposed.open; let origin: Element | null = null; let closedBeforeOpen = false
 vi.spyOn(exposed, 'open').mockImplementation(() => { origin = document.activeElement; closedBeforeOpen = !menu.open; original() })
 menu.open = true; button.focus(); button.click(); await flushPromises()
 expect(closedBeforeOpen).toBe(true); expect(origin).toBe(summary)
 expect(w.getComponent(SecretsDialog).getComponent(Dialog).props('modelValue')).toBe(true)
})

it.each(['Delete', 'Backspace'])('blocks background %s while a visible dialog owns editing, even with focus outside', async key => {
 const w = await render(); w.getComponent(Canvas).vm.$emit('selection-change', ['body_a']); await flushPromises()
 const original = JSON.stringify(w.getComponent(Canvas).props('nodes'))
 const modal = document.createElement('section'); modal.setAttribute('role', 'dialog'); document.body.append(modal)
 const summary = w.get('details.designer-advanced > summary').element as HTMLElement; summary.focus()
 const blocked = new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }); summary.dispatchEvent(blocked); await flushPromises()
 expect(hooks.confirm).not.toHaveBeenCalled(); expect(blocked.defaultPrevented).toBe(false)
 expect(JSON.stringify(w.getComponent(Canvas).props('nodes'))).toBe(original)
 modal.style.display = 'none'
 summary.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true })); await flushPromises()
 expect(hooks.confirm).toHaveBeenCalledTimes(1)
})
it.each(['event-flag', 'composition-session'])('does not interpret IME deletion as a canvas command: %s', async mode => {
 const w = await render(); w.getComponent(Canvas).vm.$emit('selection-change', ['body_a']); await flushPromises()
 if (mode === 'composition-session') document.dispatchEvent(new CompositionEvent('compositionstart', { bubbles: true }))
 const event = new KeyboardEvent('keydown', { key: 'Backspace', bubbles: true, cancelable: true, isComposing: mode === 'event-flag' })
 document.dispatchEvent(event); await flushPromises()
 expect(hooks.confirm).not.toHaveBeenCalled(); expect(event.defaultPrevented).toBe(false)
 if (mode === 'composition-session') document.dispatchEvent(new CompositionEvent('compositionend', { bubbles: true }))
 document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Delete', cancelable: true })); await flushPromises()
 expect(hooks.confirm).toHaveBeenCalledTimes(1)
})
