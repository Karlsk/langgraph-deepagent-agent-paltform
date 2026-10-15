// @vitest-environment happy-dom
import { advancedValue } from '../helpers/bindingEditor'
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ConditionEdgeDialog from '@/views/workflow/canvas/ConditionEdgeDialog.vue'
import NodePickerDialog from '@/views/workflow/canvas/NodePickerDialog.vue'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import { definitionToV2Graph } from '@/workflow/v2Graph'
import { createBlankWorkflow, type NodeV2DTO } from '@/workflow/v2Model'
const stubs = { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } }
describe('v2 topology controls', () => {
  it.each(['eq', 'ne', 'contains', 'not_contains', 'gt', 'ge', 'lt', 'le', 'is_empty', 'not_empty', 'truthy', 'in', 'not_in'])('edits %s with typed operands and label', async op => {
    const wrapper = mount(ConditionEdgeDialog, { props: { modelValue: true, edge: { source: 'a', target: 'b', condition: null, label: 'route' }, nodeNames: [{ key: 'a', name: 'A' }, { key: 'b', name: 'B' }] }, global: { stubs } })
    await wrapper.get('[data-testid="condition-op"]').setValue(op)
    await advancedValue(wrapper, 'condition-left', '{"ref":["nodes","a","outputs","value"]}')
    const unary = ['is_empty', 'not_empty', 'truthy'].includes(op)
    if (!unary) await advancedValue(wrapper, 'condition-right', '[1,true,"x"]')
    await wrapper.get('[data-testid="edge-label"]').setValue('changed')
    await wrapper.get('[data-testid="edge-confirm"]').trigger('click')
    expect(wrapper.emitted('confirm')?.[0][0]).toEqual({ target: 'b', label: 'changed', condition: { op, left: { ref: ['nodes', 'a', 'outputs', 'value'] }, right: unary ? null : [1, true, 'x'] } })
  })
  it('node picker exposes the six executable node types in categories plus the output entry', () => {
    const wrapper = mount(NodePickerDialog, { props: { workflowKind: 'task' }, global: { stubs } })
    expect(wrapper.findAll('[data-testid^="node-picker-item-"]')).toHaveLength(7)
    expect(wrapper.get('[data-testid="node-picker-category-model"]').text()).toBe('语言模型')
    expect(wrapper.get('[data-testid="node-picker-category-tools"]').text()).toBe('工具')
    expect(wrapper.get('[data-testid="node-picker-category-orchestration"]').text()).toBe('流程编排')
    expect(wrapper.get('[data-testid="node-picker-category-io"]').text()).toBe('输入输出')
  })
})

it('canvas presents explicit loop boundaries and unsupported body fan-out independently of layout', () => {
  const node = (key: string, type = 'python'): NodeV2DTO => ({ key, type, name: '', inputs: {}, config: {}, outputs: [], is_answer: false })
  const definition = { ...createBlankWorkflow('test', 'task'), nodes: [{ ...node('loop_a', 'loop'), config: { body: ['a', 'b', 'c'] } }, node('a'), node('b'), node('c')], edges: [{ source: 'a', target: 'b', condition: null, label: null }, { source: 'a', target: 'c', condition: null, label: null }] }
  const graph = definitionToV2Graph(definition)
  const wrapper = mount(WorkflowCanvas, { props: { nodes: graph.nodes, edges: graph.edges }, global: { stubs: { VueFlow: { template: '<div><slot /></div>' }, Background: true, Controls: true, MiniMap: true } } })
  expect(wrapper.get('[data-testid="loop-boundary-loop_a"]').text()).toContain('a, b, c')
  expect(wrapper.text()).toContain('LOOP_BODY_FANOUT')
  expect(wrapper.text()).toContain('不支持')
})
it('flags nested loops and crossing body boundaries instead of advertising supported topology', () => {
  const node = (key: string, type: string, body: string[]): NodeV2DTO => ({ key, type, name: '', inputs: {}, config: { body }, outputs: [], is_answer: false })
  const graph = definitionToV2Graph({ ...createBlankWorkflow('t', 'task'), nodes: [node('outer', 'loop', ['inner']), node('inner', 'loop', ['body']), node('body', 'python', [])], edges: [{ source: 'inner', target: 'END', condition: null, label: null }] })
  const wrapper = mount(WorkflowCanvas, { props: { nodes: graph.nodes, edges: graph.edges }, global: { stubs: { VueFlow: { template: '<div><slot /></div>' }, Background: true, Controls: true, MiniMap: true } } })
  expect(wrapper.text()).toContain('LOOP_NESTING_FORBIDDEN')
  expect(wrapper.text()).toContain('LOOP_BODY_INVALID')
})
it('renders fan-out and join candidates and preserves edge labels in projection', () => {
  const node = (key: string): NodeV2DTO => ({ key, type: 'python', name: '', inputs: {}, config: {}, outputs: [], is_answer: false })
  const graph = definitionToV2Graph({ ...createBlankWorkflow('t', 'task'), nodes: ['a','b','c','d'].map(node), edges: [['a','b'],['a','c'],['b','d'],['c','d']].map(([source,target], i) => ({ source, target, condition: null, label: `branch${i}` })) })
  const wrapper = mount(WorkflowCanvas, { props: { nodes: graph.nodes, edges: graph.edges }, global: { stubs: { VueFlow: { template: '<div><slot /></div>' }, Background: true, Controls: true, MiniMap: true } } })
  expect(wrapper.text()).toContain('fan-out：a')
  expect(wrapper.text()).toContain('汇合候选：d')
  expect(graph.edges.map(e => e.label)).toEqual(['branch0','branch1','branch2','branch3'])
})
it('projects body ownership onto nodes without changing explicit DSL membership', () => {
  const base: NodeV2DTO = { key: 'loop_a', type: 'loop', name: '', inputs: {}, config: { body: ['body_a'] }, outputs: [], is_answer: false }
  const definition = { ...createBlankWorkflow('t', 'task'), nodes: [base, { ...base, key: 'body_a', type: 'python', config: {} }] }
  const graph = definitionToV2Graph(definition)
  expect(graph.nodes[1].data).toHaveProperty('loopOwners', ['loop_a'])
  expect(definition.nodes[0].config.body).toEqual(['body_a'])
})
