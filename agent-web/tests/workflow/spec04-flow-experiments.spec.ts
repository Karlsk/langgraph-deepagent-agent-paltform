// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { VueFlow, useVueFlow, type NodeChange } from '@vue-flow/core'
import { defineComponent, h, nextTick, ref, type Component } from 'vue'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'

// Happy DOM has no layout engine: provide only measurement, never selection/drag handlers.
function dimensions(element: HTMLElement): { width: number; height: number } {
  return element.classList.contains('vue-flow__node') ? { width: 100, height: 60 } : { width: 800, height: 600 }
}
class LayoutObserver {
  constructor(private callback: ResizeObserverCallback) {}
  observe(element: HTMLElement) {
    const { width, height } = dimensions(element)
    const size = [{ inlineSize: width, blockSize: height }]
    const entry: ResizeObserverEntry = { target: element, contentRect: element.getBoundingClientRect(), borderBoxSize: size, contentBoxSize: size, devicePixelContentBoxSize: size }
    queueMicrotask(() => this.callback([entry], this as unknown as ResizeObserver))
  }
  unobserve() {}
  disconnect() {}
}
let cleanup: (() => void) | undefined
beforeEach(() => {
  vi.stubGlobal('ResizeObserver', LayoutObserver)
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
    const { width, height } = dimensions(this)
    return { x: 0, y: 0, left: 0, top: 0, right: width, bottom: height, width, height, toJSON: () => ({}) } as DOMRect
  })
  vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockImplementation(function (this: HTMLElement) { return dimensions(this).width })
  vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockImplementation(function (this: HTMLElement) { return dimensions(this).height })
})
afterEach(() => { cleanup?.(); cleanup = undefined; vi.restoreAllMocks(); vi.unstubAllGlobals() })

async function recipe(container = false) {
  const nodes = ref(['first', 'second'].map((id, i) => ({ id, type: container ? 'loop' : 'workflow', position: { x: 20 + i * 180, y: 20 }, data: { ...(container ? { loopBounds: { width: 260, height: 180 } } : {}), node: { key: id, type: 'loop', name: id, config: { body: [] }, inputs: {}, outputs: [], is_answer: false } } })))
  const updates: unknown[] = []
  const readonly = ref(false)
  const Harness = defineComponent({ setup: () => () => h(WorkflowCanvas as Component, {
    nodes: nodes.value, edges: [], readonly: readonly.value, 'onUpdate:nodes': (next: typeof nodes.value) => { updates.push(structuredClone(next)); nodes.value = next },
  }) })
  const wrapper = mount(Harness, { attachTo: document.body })
  cleanup = () => wrapper.unmount()
  await flushPromises()
  const flow = wrapper.findComponent(VueFlow)
  const store = useVueFlow(flow.props('id'))
  store.nodeDragThreshold.value = 1
  store.autoPanOnNodeDrag.value = false
  store.updateNodeDimensions(nodes.value.map(node => ({ id: node.id, nodeElement: wrapper.get(`[data-id="${node.id}"]`).element as HTMLDivElement, forceUpdate: true })))
  await nextTick()
  return { wrapper, flow, store, nodes, updates, readonly }
}
async function mouse(element: EventTarget, type: string, x: number, y: number) {
  element.dispatchEvent(new MouseEvent(type, { clientX: x, clientY: y, button: 0, buttons: type === 'mouseup' ? 0 : 1, bubbles: true, cancelable: true, view: window }))
  await nextTick()
}

describe('Spec 04 installed controlled Vue Flow event recipe (synthetic DOM mouse, measured layout)', () => {
  it('dimensions, selection and controlled feedback do not commit layout', async () => {
    const r = await recipe()
    await r.wrapper.get('[data-id="first"]').trigger('click')
    await nextTick()
    expect(r.store.getSelectedNodes.value.map(n => n.id)).toEqual(['first'])
    expect(r.updates).toEqual([])
    expect(r.wrapper.find('[data-id="first"] .vue-flow__handle').exists()).toBe(true)
    const position = r.store.screenToFlowCoordinate({ x: 40, y: 50 })
    expect(Number.isFinite(position.x) && Number.isFinite(position.y)).toBe(true)
  })
  it('records real d3 drag lifecycle, terminal dragging=false and feedback without loops', async () => {
    const r = await recipe()
    r.store.nodeDragThreshold.value = 0; await nextTick()
    const first = r.wrapper.get('[data-id="first"]').element
    await mouse(first, 'mousedown', 30, 30)
    await mouse(window, 'mousemove', 90, 70)
    await mouse(window, 'mousemove', 120, 100)
    await mouse(window, 'mouseup', 120, 100)
    expect(r.flow.emitted('nodeDragStart')).toHaveLength(1)
    expect(r.flow.emitted('nodeDragStop')).toHaveLength(1)
    const positions = (r.flow.emitted('nodesChange') ?? []).flat(2) as NodeChange[]
    expect(positions.some(c => c.type === 'position' && c.dragging === false)).toBe(true)
    const count = r.updates.length
    await flushPromises()
    expect(r.updates).toHaveLength(count)
    console.info('spec04_drag_recipe', JSON.stringify({ start: r.flow.emitted('nodeDragStart')?.length, drag: r.flow.emitted('nodeDrag')?.length, stop: r.flow.emitted('nodeDragStop')?.length, changes: positions.filter(c => c.type === 'position'), commits: count }))
  })
  it('multi-selection drag carries both nodes and readonly prevents a later commit', async () => {
    const r = await recipe()
    await r.wrapper.get('[data-id="first"]').trigger('click')
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Control', code: 'ControlLeft', ctrlKey: true, bubbles: true }))
    await nextTick()
    await r.wrapper.get('[data-id="second"]').trigger('click', { ctrlKey: true })
    document.dispatchEvent(new KeyboardEvent('keyup', { key: 'Control', code: 'ControlLeft', bubbles: true }))
    await nextTick()
    expect(r.store.getSelectedNodes.value.map(n => n.id)).toEqual(['first', 'second'])
    r.store.nodeDragThreshold.value = 0; await nextTick()
    await mouse(r.wrapper.get('[data-id="first"]').element, 'mousedown', 30, 30)
    await mouse(window, 'mousemove', 90, 70)
    await mouse(window, 'mouseup', 90, 70)
    expect(r.nodes.value.map(n => n.position)).toEqual([{ x: 80, y: 60 }, { x: 260, y: 60 }])
    const count = r.updates.length
    r.readonly.value = true; await nextTick()
    await mouse(r.wrapper.get('[data-id="first"]').element, 'mousedown', 90, 70)
    await mouse(window, 'mousemove', 150, 100)
    await mouse(window, 'mouseup', 150, 100)
    expect(r.updates).toHaveLength(count)
  })
  it('one continuous drag commits only once', async () => {
    const r = await recipe()
    r.store.nodeDragThreshold.value = 0; await nextTick()
    await mouse(r.wrapper.get('[data-id="first"]').element, 'mousedown', 30, 30)
    await mouse(window, 'mousemove', 90, 70)
    await mouse(window, 'mousemove', 120, 100)
    await mouse(window, 'mouseup', 120, 100)
    expect(r.updates).toHaveLength(1)
  })
  it('Escape cancels a preview drag without committing and the next drag still works', async () => {
    const r = await recipe(); r.store.nodeDragThreshold.value = 0; await nextTick()
    const first = r.wrapper.get('[data-id="first"]').element
    await mouse(first, 'mousedown', 30, 30)
    await mouse(window, 'mousemove', 90, 70)
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await nextTick()
    await mouse(window, 'mouseup', 90, 70)
    expect(r.updates).toEqual([])
    expect(r.nodes.value[0].position).toEqual({ x: 20, y: 20 })
    await mouse(first, 'mousedown', 30, 30)
    await mouse(window, 'mousemove', 60, 60)
    await mouse(window, 'mouseup', 60, 60)
    expect(r.updates).toHaveLength(1)
    expect(r.nodes.value[0].position).toEqual({ x: 50, y: 50 })
  })
  it('a readonly transition cancels an in-progress gesture and restores the projection', async () => {
    const r = await recipe(); r.store.nodeDragThreshold.value = 0; await nextTick()
    await mouse(r.wrapper.get('[data-id="first"]').element, 'mousedown', 30, 30)
    await mouse(window, 'mousemove', 90, 70)
    r.readonly.value = true; await nextTick()
    await mouse(window, 'mouseup', 90, 70)
    expect(r.updates).toEqual([])
    expect(r.store.findNode('first')?.position).toEqual({ x: 20, y: 20 })
  })

  it('drags the installed custom Loop renderer once and binds outer handles to the Loop identity', async () => {
    const r = await recipe(true); r.store.nodeDragThreshold.value = 0; await nextTick()
    expect(r.wrapper.find('[data-testid="loop-container-first"]').exists()).toBe(true)
    const handles = r.wrapper.findAll('[data-id="first"] .vue-flow__handle')
    expect(handles).toHaveLength(2)
    expect(handles.every(handle => handle.attributes('data-nodeid') === 'first')).toBe(true)
    await mouse(r.wrapper.get('[data-testid="loop-container-first"] header').element, 'mousedown', 30, 30)
    await mouse(window, 'mousemove', 90, 70)
    await mouse(window, 'mouseup', 90, 70)
    expect(r.updates).toHaveLength(1)
    expect(r.nodes.value[0].position).toEqual({ x: 80, y: 60 })
  })

})
