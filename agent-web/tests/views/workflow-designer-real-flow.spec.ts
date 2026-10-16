// @vitest-environment happy-dom
import descriptorsFixture from '../fixtures/node-descriptors.json'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { VueFlow } from '@vue-flow/core'
import { ElMessageBox } from 'element-plus'
import type { Component } from 'vue'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'

const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('@/api/provider', () => ({ listProviders: vi.fn().mockResolvedValue([]), listAllProviderModels: vi.fn().mockResolvedValue([]) }))
vi.mock('vue-router', () => ({ useRoute: () => ({ name: 'workflow-design', params: { workflowId: 'rich' } }), useRouter: () => ({ replace: vi.fn() }), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: { confirm: vi.fn() } }))

beforeEach(() => {
  vi.clearAllMocks()
  api.listNodeDescriptors.mockResolvedValue(structuredClone(descriptorsFixture))
  api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow))
  api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true })
})

describe('designer with installed Vue Flow', () => {
  it('does not mark load dirty, then persists a real position-change event in ui_layout', async () => {
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    expect(wrapper.text()).not.toContain('未保存')
    const flow = wrapper.findComponent(VueFlow)
    expect(flow.exists()).toBe(true)
    flow.vm.$emit('nodesChange', [{ type: 'position', id: 'fetch', position: { x: 321, y: 123 }, dragging: false }])
    await flushPromises()
    expect(wrapper.text()).toContain('未保存')
    expect((wrapper.find('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).toContain('"x": 321')
    wrapper.unmount()
  })

  it('ignores a real Vue Flow position event while save has locked the canvas', async () => {
    let releasePut!: (value: unknown) => void
    api.validateWorkflow.mockResolvedValueOnce({ definition: richWorkflow, catalog: {}, warnings: [] })
    api.saveWorkflow.mockReturnValueOnce(new Promise((resolve) => { releasePut = resolve }))
    const wrapper = mount(WorkflowDesignerView as Component)
    await flushPromises()
    await wrapper.find('[data-testid="save-button"]').trigger('click')
    await flushPromises()
    const flow = wrapper.findComponent(VueFlow)
    expect(flow.props('nodesDraggable')).toBe(false)
    flow.vm.$emit('nodesChange', [{ type: 'position', id: 'fetch', position: { x: 999, y: 999 }, dragging: false }])
    await flushPromises()
    releasePut({ ...cloneWorkflow(richWorkflow), version: 8 })
    await flushPromises()
    expect((wrapper.find('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value).toContain('"x": 10')
    expect(wrapper.text()).not.toContain('未保存')
    wrapper.unmount()
  })
})

it.each(['panel', 'menu', 'keyboard', 'batch'])('deletes the same document through %s', async entry => {
  const wrapper = mount(WorkflowDesignerView as Component)
  await flushPromises()
  const canvas = wrapper.findComponent({ name: 'WorkflowCanvas' })
  if (entry === 'panel') {
    canvas.vm.$emit('select-node', 'body_a')
    await flushPromises()
    wrapper.findComponent({ name: 'NodeConfigPanel' }).vm.$emit('remove-node', 'body_a')
  } else if (entry === 'menu') {
    canvas.vm.$emit('node-context-menu', { clientX: 0, clientY: 0, flowPosition: { x: 0, y: 0 }, nodeId: 'body_a' })
    await flushPromises()
    await wrapper.get('[data-testid="ctx-item-remove"]').trigger('click')
  } else if (entry === 'keyboard') {
    canvas.vm.$emit('selection-change', ['body_a'])
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Delete' }))
  } else canvas.vm.$emit('delete-nodes', ['body_a'])
  await flushPromises()
  const draft = JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
  expect(draft.nodes.map((node: { key: string }) => node.key)).toEqual(['fetch', 'loop_a'])
  expect(draft.nodes[1].config.body).toEqual([])
  expect(draft.edges).toEqual(richWorkflow.edges)
  wrapper.unmount()
})

it('stale confirmation does not overwrite a newer document; input Delete does not delete nodes', async () => {
  let release!: () => void
  vi.mocked(ElMessageBox.confirm).mockReturnValueOnce(new Promise<void>(resolve => { release = resolve }) as never)
  const wrapper = mount(WorkflowDesignerView as Component)
  await flushPromises()
  const canvas = wrapper.findComponent({ name: 'WorkflowCanvas' })
  canvas.vm.$emit('delete-nodes', ['body_a'])
  await flushPromises()
  const documentInput = wrapper.get('[data-testid="workflow-json"]')
  const next = cloneWorkflow(richWorkflow); next.name = 'Changed while confirming'
  await documentInput.setValue(JSON.stringify(next))
  release(); await flushPromises()
  expect((documentInput.element as HTMLTextAreaElement).value).toContain('Changed while confirming')
  expect((documentInput.element as HTMLTextAreaElement).value).toContain('"key": "body_a"')
  canvas.vm.$emit('selection-change', ['body_a'])
  await documentInput.trigger('keydown', { key: 'Delete' })
  await flushPromises()
  expect((documentInput.element as HTMLTextAreaElement).value).toContain('"key": "body_a"')
  wrapper.unmount()
})

it.each(['keep', 'members', 'cancel'])('loop deletion explicitly selects %s', async policy => {
  const wrapper = mount(WorkflowDesignerView as Component)
  await flushPromises()
  wrapper.findComponent({ name: 'WorkflowCanvas' }).vm.$emit('delete-nodes', ['loop_a'])
  await flushPromises()
  expect(wrapper.find('[data-testid="loop-deletion-choice"]').exists()).toBe(true)
  await wrapper.get(`[data-testid="loop-delete-${policy}"]`).trigger('click')
  await flushPromises()
  const draft = JSON.parse((wrapper.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
  expect(draft.nodes.some((node: { key: string }) => node.key === 'loop_a')).toBe(policy === 'cancel')
  expect(draft.nodes.some((node: { key: string }) => node.key === 'body_a')).toBe(policy !== 'members')
  expect(ElMessageBox.confirm).toHaveBeenCalledTimes(policy === 'cancel' ? 0 : 1)
  wrapper.unmount()
})

it('invalid node JSON is repairable or explicitly discarded, never silently lost on close', async () => {
  const wrapper = mount(WorkflowDesignerView as Component, { global: { stubs: { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } } } })
  await flushPromises()
  const canvas = wrapper.findComponent({ name: 'WorkflowCanvas' })
  canvas.vm.$emit('select-node', 'body_a')
  await flushPromises()
  const text = wrapper.get('[data-testid="node-json"]')
  await text.setValue('{')
  expect(wrapper.get('[data-testid="node-config-close"]').attributes('disabled')).toBeDefined()
  expect((text.element as HTMLTextAreaElement).value).toBe('{')
  await text.setValue(JSON.stringify({ ...richWorkflow.nodes[2], inputs: { user_prompt: { ref: ['nodes', 'deleted', 'outputs', 'x'] } } }))
  expect(wrapper.get('[data-testid="node-config-close"]').attributes('disabled')).toBeUndefined()
  await text.setValue('{bad')
  await wrapper.get('[data-testid="discard-node-draft"]').trigger('click')
  await flushPromises()
  canvas.vm.$emit('select-node', 'body_a')
  await flushPromises()
  expect((wrapper.get('[data-testid="node-json"]').element as HTMLTextAreaElement).value).toContain('"deleted"')
  expect(wrapper.get('[data-testid="node-config-close"]').attributes('disabled')).toBeUndefined()
  wrapper.unmount()
})
it('commits a mixed real/input/note drag once, preserving layout extensions, and undoes it atomically', async () => {
  const initial = cloneWorkflow(richWorkflow)
  initial.ui_layout.pseudo = { input: Object.assign({ x: -320, y: 0 }, { opaque: false }) }
  initial.ui_layout.comments = [Object.assign({ id: 'note', x: 1, y: 2, width: 200, height: 120, text: 'Note' }, { opaque: { keep: true } })]
  api.getWorkflow.mockResolvedValueOnce(initial)
  const w = mount(WorkflowDesignerView as Component); await flushPromises()
  const flow = w.findComponent(VueFlow)
  flow.vm.$emit('nodesChange', [
    { id: 'fetch', type: 'position', position: { x: 110, y: 120 }, dragging: true },
    { id: '__io_input__', type: 'position', position: { x: -220, y: 100 }, dragging: true },
    { id: '__note_note', type: 'position', position: { x: 101, y: 102 }, dragging: true },
  ])
  await flushPromises()
  const read = () => JSON.parse((w.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
  expect(read()).toEqual(initial)
  flow.vm.$emit('nodesChange', [{ id: 'fetch', type: 'position', dragging: false }, { id: '__io_input__', type: 'position', dragging: false }, { id: '__note_note', type: 'position', dragging: false }])
  await flushPromises()
  expect(read().ui_layout.pseudo.input).toEqual({ x: -220, y: 100, opaque: false })
  expect(read().ui_layout.comments[0]).toMatchObject({ x: 101, y: 102, opaque: { keep: true } })
  await w.get('[data-testid="editor-undo"]').trigger('click'); await flushPromises()
  expect(read()).toEqual(initial)
  expect(w.get('[data-testid="editor-undo"]').attributes('disabled')).toBeDefined()
  w.unmount()
})
