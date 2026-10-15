// @vitest-environment happy-dom
import { expect, it, vi } from 'vitest'
import { defineComponent, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import NodeConfigPanel from '@/views/workflow/panel/NodeConfigPanel.vue'
import ConditionEdgeDialog from '@/views/workflow/canvas/ConditionEdgeDialog.vue'
import { createBlankWorkflow, type NodeV2DTO } from '@/workflow/v2Model'
const api = vi.hoisted(() => ({ validateWorkflow: vi.fn() }))
vi.mock('@/api/workflow', () => api)
it('sends exact Loop initial/late consumer paths and changes phase when first-check policy changes', async () => {
  api.validateWorkflow.mockImplementation(async request => ({ definition: request.definition, catalog: {}, warnings: [], candidates: { revision: 'offline', entries: [] } }))
  const node: NodeV2DTO = { key: 'loop', type: 'loop', name: '', inputs: {}, outputs: [], is_answer: false, config: { body: ['body'], items: [], exit_when: { op: 'truthy', left: { ref: ['nodes', 'body', 'outputs', 'value'] }, right: null }, check_before_first: false } }
  const definition = { ...createBlankWorkflow('loop', 'task'), nodes: [node] }
  const wrapper = mount(defineComponent({ components: { NodeConfigPanel }, setup: () => ({ node: ref(node), definition }), template: '<NodeConfigPanel :node="node" :definition="definition" @update:node="node = {...node, ...$event}" />' }))
  await flushPromises()
  expect(api.validateWorkflow).toHaveBeenCalledWith(expect.objectContaining({ consumer: { node_key: 'loop', field_path: ['nodes', '0', 'config', 'exit_when', 'left'], phase: 'loop-condition-late', binding_mode: 'ref' } }))
  await wrapper.get('[data-testid="loop-check_before_first"]').setValue(true)
  await flushPromises()
  expect(api.validateWorkflow).toHaveBeenCalledWith(expect.objectContaining({ consumer: { node_key: 'loop', field_path: ['nodes', '0', 'config', 'exit_when', 'left'], phase: 'loop-condition-initial', binding_mode: 'ref' } }))
  expect(wrapper.get('[data-testid="node-outputs-title"]').text()).toContain('只读')
})
it('keeps the edge source owner and after-node phase through operand editing', async () => {
  api.validateWorkflow.mockClear()
  const definition = createBlankWorkflow('edge', 'task')
  const wrapper = mount(ConditionEdgeDialog, { props: { modelValue: true, definition, nodeNames: [], edge: { source: 'source', target: 'END', condition: { op: 'truthy', left: { ref: ['input', 'flag'] }, right: null }, label: null }, consumer: { node_key: 'source', field_path: ['edges', '2', 'condition'], phase: 'edge-condition', binding_mode: 'ref' } }, global: { stubs: { ElDialog: { template: '<div><slot /></div>' } } } })
  await flushPromises()
  expect(api.validateWorkflow).toHaveBeenCalledWith(expect.objectContaining({ consumer: { node_key: 'source', field_path: ['edges', '2', 'condition', 'left'], phase: 'edge-condition', binding_mode: 'ref' } }))
  wrapper.unmount()
})
