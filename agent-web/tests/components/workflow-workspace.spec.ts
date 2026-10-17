// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import Workspace from '@/views/workflow/WorkflowWorkspace.vue'
let resize: ResizeObserverCallback
const disconnect = vi.fn()
const wrappers: VueWrapper[] = []
beforeEach(() => {
  vi.stubGlobal('innerWidth', 1440)
  vi.stubGlobal('ResizeObserver', class {
    constructor(callback: ResizeObserverCallback) { resize = callback }
    observe() {}
    disconnect = disconnect
  })
})
afterEach(() => { wrappers.splice(0).forEach(w => w.unmount()); document.body.innerHTML = ''; vi.unstubAllGlobals(); vi.clearAllMocks() })
const Counter = defineComponent({ props: ['id'], setup(props) { const n = ref(0); return () => h('button', { 'data-testid': props.id, onClick: () => n.value++ }, String(n.value)) } })
function render() {
  const wrapper = mount(Workspace, { attachTo: document.body, props: { rightOpen: true, bottomOpen: false, bottomAvailable: true }, slots: { canvas: () => h(Counter, { id: 'canvas-state' }), right: () => h(Counter, { id: 'right-state' }), bottom: () => h(Counter, { id: 'bottom-state' }) } })
  wrappers.push(wrapper)
  return wrapper
}
async function measure(wrapper: VueWrapper, width = 1240, height = 720) {
  resize([{ target: wrapper.get('[data-testid="workspace-stage"]').element, contentRect: { width, height } } as ResizeObserverEntry], {} as ResizeObserver)
  await flushPromises()
}
it('preserves canvas and panel state while hiding inaccessible content', async () => {
  const w = render(); await measure(w)
  await w.get('[data-testid="canvas-state"]').trigger('click'); await w.get('[data-testid="right-state"]').trigger('click')
  const canvas = w.get('[data-testid="canvas-state"]').element
  await w.setProps({ rightOpen: false })
  expect(w.get('[data-testid="workspace-right"]').attributes('aria-hidden')).toBe('true')
  expect(w.get('[data-testid="workspace-right"]').attributes('inert')).toBeDefined()
  await w.setProps({ rightOpen: true, bottomOpen: true })
  expect(w.get('[data-testid="canvas-state"]').element).toBe(canvas)
  expect(w.get('[data-testid="canvas-state"]').text()).toBe('1')
  expect(w.get('[data-testid="right-state"]').text()).toBe('1')
  expect(w.get('[data-testid="workspace-bottom"]').attributes('aria-hidden')).toBeUndefined()
})
it('resizes by keyboard and pointer within the measured canvas constraint', async () => {
  const w = render(); await measure(w, 1120)
  const separator = w.get('[data-testid="workspace-right-resizer"]')
  expect(separator.attributes('aria-valuenow')).toBe('360')
  await separator.trigger('keydown', { key: 'ArrowLeft' })
  expect(Number(separator.attributes('aria-valuenow'))).toBeLessThanOrEqual(360)
  await separator.trigger('pointerdown', { clientX: 900 })
  window.dispatchEvent(new MouseEvent('pointermove', { clientX: 1200 }))
  window.dispatchEvent(new MouseEvent('pointerup'))
  await flushPromises()
  expect(Number(separator.attributes('aria-valuenow'))).toBe(320)
})
it('closes overlays with Escape, leaves foreground dialogs alone and restores the trigger', async () => {
  const trigger = document.createElement('button'); document.body.append(trigger); trigger.focus()
  const w = render(); await measure(w, 768); vi.stubGlobal('innerWidth', 768); window.dispatchEvent(new Event('resize')); await flushPromises()
  expect(w.get('[data-testid="workspace-right"]').classes()).toContain('is-overlay')
  const modal = document.createElement('div'); modal.setAttribute('role', 'dialog'); const input = document.createElement('input'); modal.append(input); document.body.append(modal)
  input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
  expect(w.emitted('update:rightOpen')).toBeUndefined()
  await w.get('[data-testid="workspace-right"]').trigger('keydown', { key: 'Escape' })
  expect(w.emitted('update:rightOpen')?.at(-1)).toEqual([false])
  await w.setProps({ rightOpen: false }); await flushPromises(); expect(document.activeElement).toBe(trigger)
})
it('uses the most recently opened panel in a small viewport and cleans the observer', async () => {
  const w = render(); await measure(w, 768, 350)
  await w.setProps({ bottomOpen: true })
  expect(w.emitted('update:rightOpen')?.at(-1)).toEqual([false])
  await w.setProps({ rightOpen: false })
  expect(w.get('[data-testid="workspace-bottom"]').classes()).toContain('is-overlay')
  w.unmount(); wrappers.splice(wrappers.indexOf(w), 1)
  expect(disconnect).toHaveBeenCalledTimes(1)
})
it('offers no empty bottom feature when no run content exists', () => {
  const w = render()
  return w.setProps({ bottomAvailable: false }).then(() => expect(w.find('[data-testid="workspace-bottom-toggle"]').exists()).toBe(false))
})
