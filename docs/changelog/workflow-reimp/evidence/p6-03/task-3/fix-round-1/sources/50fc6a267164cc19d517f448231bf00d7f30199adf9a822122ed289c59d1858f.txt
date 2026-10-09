// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { VueFlow, useVueFlow, type NodeChange, type NodeMouseEvent, type VueFlowStore } from '@vue-flow/core'
import { defineComponent, h, nextTick, ref, type Component, watch } from 'vue'
import { definitionToV2Graph, applyV2Graph, type V2GraphNode } from '@/workflow/v2Graph'
import { createBlankWorkflow } from '@/workflow/v2Model'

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

async function mountedRecipe(nodeDragThreshold = 1) {
  const definition = createBlankWorkflow('unsaved_source', 'task')
  definition.entry_point = 'first'
  definition.nodes = ['first', 'second', 'third'].map(key => ({ key, type: 'future_plugin', name: key, inputs: {}, config: { opaque: 'keep' }, outputs: [], is_answer: false }))
  definition.ui_layout = { nodes: { first: { x: 20, y: 20 }, second: { x: 180, y: 20 }, third: { x: 500, y: 300 } } }
  const original = structuredClone(definition)
  const graph = definitionToV2Graph(definition)
  const focus = ref<string | null>(null)
  const formDraft = ref('unsaved configuration text')
  const events: NodeChange[][] = []
  const selection = ref<string[]>([])
  let store: VueFlowStore
  const Harness = defineComponent({
    setup() {
      store = useVueFlow('snippet-exp')
      // nodesChange handlers run before VueFlow's default apply handler; watch derived selection.
      watch(() => store.getSelectedNodes.value.map(node => node.id), (keys) => {
        selection.value = keys.filter(key => definition.nodes.some(node => node.key === key))
      })
      return () => h('div', [
        h('textarea', { class: 'config-draft', value: formDraft.value, onInput: (event: Event) => { formDraft.value = (event.target as HTMLTextAreaElement).value } }),
        h(VueFlow as Component, {
          id: 'snippet-exp', nodes: graph.nodes.map(node => ({ ...node, type: 'default' })), edges: [],
          nodeDragThreshold, multiSelectionKeyCode: 'Control', panOnDrag: false, autoPanOnNodeDrag: false,
          onNodeClick: ({ node }: NodeMouseEvent) => { focus.value = node.id },
          onNodesChange: (changes: NodeChange[]) => {
            events.push(changes)
          },
        }),
      ])
    },
  })
  const wrapper = mount(Harness, { attachTo: document.body })
  cleanup = () => wrapper.unmount()
  await flushPromises()
  await nextTick()
  // Real measurement action; no selected/position values are written by the test.
  store!.updateNodeDimensions(graph.nodes.map(node => ({ id: node.id, nodeElement: wrapper.get(`[data-id="${node.id}"]`).element as HTMLDivElement, forceUpdate: true })))
  await nextTick()
  expect(store!.findNode('first')?.dimensions).toEqual({ width: 100, height: 60 })
  events.length = 0 // Ignore only initial measurement events before any user interaction.
  return { wrapper, store: store!, definition, original, graph, focus, formDraft, events, selection }
}

async function key(type: 'keydown' | 'keyup', value: string) {
  document.dispatchEvent(new KeyboardEvent(type, { key: value, code: value === 'Control' ? 'ControlLeft' : 'ShiftLeft', ctrlKey: value === 'Control', shiftKey: value === 'Shift', bubbles: true }))
  await nextTick()
}

async function mouse(element: EventTarget, type: string, x: number, y: number) {
  element.dispatchEvent(new MouseEvent(type, { clientX: x, clientY: y, button: 0, buttons: type === 'mouseup' ? 0 : 1, bubbles: true, cancelable: true, view: window }))
  await nextTick()
}

describe('EXP-P6-03 installed VueFlow DOM selection recipe', () => {
  it('modifier clicks build a temporary set while configuration focus and draft stay separate from DSL', async () => {
    const recipe = await mountedRecipe()
    await recipe.wrapper.get('[data-id="first"]').trigger('click')
    expect(recipe.focus.value).toBe('first')
    expect(recipe.store.getSelectedNodes.value.map(node => node.id)).toEqual(['first'])
    await key('keydown', 'Control')
    await recipe.wrapper.get('[data-id="second"]').trigger('click', { ctrlKey: true })
    await key('keyup', 'Control')
    expect(recipe.store.getSelectedNodes.value.map(node => node.id)).toEqual(['first', 'second'])
    expect(recipe.selection.value).toEqual(['first', 'second'])
    expect(recipe.focus.value).toBe('second')
    await recipe.wrapper.get('.config-draft').setValue('edited but unsaved configuration')
    ;(recipe.wrapper.get('.config-draft').element as HTMLTextAreaElement).focus()
    expect(document.activeElement).toBe(recipe.wrapper.get('.config-draft').element)
    expect(recipe.store.getSelectedNodes.value).toHaveLength(2)
    expect(recipe.formDraft.value).toBe('edited but unsaved configuration')
    expect(recipe.events.flat().every(change => change.type === 'select')).toBe(true)
    const saved = applyV2Graph(recipe.definition, recipe.store.nodes.value as V2GraphNode[], [], recipe.graph.baseline)
    expect(saved).toEqual(recipe.original)
    expect(recipe.definition).toEqual(recipe.original)
    expect(saved.nodes.every(node => !('selected' in node))).toBe(true)
  })

  it('shift pointer box selects measured nodes without changing the focused configuration or DSL', async () => {
    const recipe = await mountedRecipe()
    await recipe.wrapper.get('[data-id="third"]').trigger('click')
    expect(recipe.focus.value).toBe('third')
    await key('keydown', 'Shift')
    const pane = recipe.wrapper.get('.vue-flow__pane')
    expect(pane.classes()).toContain('selection')
    await pane.trigger('pointerdown', { clientX: 0, clientY: 0, button: 0, pointerId: 1 })
    await pane.trigger('pointermove', { clientX: 320, clientY: 100, button: 0, pointerId: 1 })
    await pane.trigger('pointerup', { clientX: 320, clientY: 100, button: 0, pointerId: 1 })
    await key('keyup', 'Shift')
    expect(recipe.store.getSelectedNodes.value.map(node => node.id)).toEqual(['first', 'second'])
    expect(recipe.wrapper.findComponent(VueFlow).emitted('selectionStart')).toHaveLength(1)
    expect(recipe.wrapper.findComponent(VueFlow).emitted('selectionEnd')).toHaveLength(1)
    expect(recipe.focus.value).toBe('third')
    expect(recipe.formDraft.value).toBe('unsaved configuration text')
    expect(applyV2Graph(recipe.definition, recipe.store.nodes.value as V2GraphNode[], [], recipe.graph.baseline)).toEqual(recipe.original)
  })

  it('real d3 drag emits position changes and projects only layout, keeping temporary selection out of declarations', async () => {
    const recipe = await mountedRecipe()
    // Zero threshold starts position tracking on mousedown; clicks use the default threshold above.
    recipe.store.nodeDragThreshold.value = 0
    await nextTick()
    const first = recipe.wrapper.get('[data-id="first"]').element
    await mouse(first, 'mousedown', 30, 30)
    await mouse(window, 'mousemove', 90, 70)
    await mouse(window, 'mousemove', 120, 100)
    await mouse(window, 'mouseup', 120, 100)
    expect(recipe.wrapper.findComponent(VueFlow).emitted('nodeDragStart')).toHaveLength(1)
    expect(recipe.wrapper.findComponent(VueFlow).emitted('nodeDragStop')).toHaveLength(1)
    expect(recipe.events.flat().some(change => change.type === 'position')).toBe(true)
    expect(recipe.store.findNode('first')?.position).toEqual({ x: 110, y: 90 })
    const saved = applyV2Graph(recipe.definition, recipe.store.nodes.value as V2GraphNode[], [], recipe.graph.baseline)
    expect(saved.nodes).toEqual(recipe.original.nodes)
    expect(saved.ui_layout.nodes?.first).toEqual({ x: 110, y: 90 })
    expect(saved.nodes.every(node => !('selected' in node) && !('dimensions' in node))).toBe(true)
    expect(recipe.definition).toEqual(recipe.original)
  })
})
