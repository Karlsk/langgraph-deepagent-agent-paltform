// @vitest-environment happy-dom
import { expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import WorkflowNode from '@/views/workflow/canvas/WorkflowNode.vue'
import LoopNode from '@/views/workflow/canvas/LoopContainerNode.vue'
import StartNode from '@/views/workflow/canvas/PseudoIoNode.vue'
import EndNode from '@/views/workflow/canvas/EndNode.vue'
import type { CanvasExecution } from '@/workflow/v2RunOverlay'
vi.mock('@vue-flow/core', async original => ({ ...await original<typeof import('@vue-flow/core')>(), Handle: { props: ['type', 'position'], template: '<span class="test-handle" :data-type="type" :data-position="position" />' } }))
const node = { key: 'n', type: 'http', name: 'Long name '.repeat(20), config: {}, inputs: { method: 'GET', url: 'https://person:password@example.test/private?key=secret' }, outputs: [], is_answer: false }
it('exposes a full name, safe single summary and the same left/right connection ports', () => {
 const w = mount(WorkflowNode, { props: { data: { node } } })
 expect(w.get('.workflow-node__name').attributes('title')).toBe(node.name)
 expect(w.get('.workflow-node__summary').text()).toBe('GET · https://example.test/…')
 expect(w.html()).not.toMatch(/password|private|key=secret/)
 expect(w.findAll('.test-handle').map(h => [h.attributes('data-type'), h.attributes('data-position')])).toEqual([['target', 'left'], ['source', 'right']])
 w.unmount()
})
it.each([WorkflowNode, LoopNode])('keeps a bounded aggregate without invocation rows or a false all-success state', component => {
 const executionInstances = ['failed', 'success', 'running'].map((status, index) => ({ instance_id: `r:${index}`, status } as CanvasExecution))
 const w = mount(component, { props: { data: { node: { ...node, type: 'loop' }, loopBounds: { width: 700, height: 400 }, executionInstances } } })
 expect(w.findAll('[data-instance-id]')).toHaveLength(0)
 expect(w.get('[data-testid="node-execution-summary"]').text()).toContain('失败 1')
 expect(w.get('[data-testid="node-execution-summary"]').text()).toContain('运行中 1')
 expect(w.get('[data-testid="node-execution-summary"]').text()).toContain('成功 1')
 w.unmount()
})
it('keeps start and END as presentation nodes with one outward or inward horizontal port', () => {
 const start = mount(StartNode, { props: { data: { io: 'input', kind: 'task', fields: [], invalid: false } } })
 const end = mount(EndNode)
 expect(start.get('.test-handle').attributes('data-position')).toBe('right')
 expect(end.get('.test-handle').attributes('data-position')).toBe('left')
 expect(start.findAll('.test-handle')).toHaveLength(1); expect(end.findAll('.test-handle')).toHaveLength(1)
 start.unmount(); end.unmount()
})
it.each([WorkflowNode, LoopNode])('marks a fully successful invocation group without treating an empty group as success', component => {
 const data = { node: { ...node, type: 'loop' }, loopBounds: { width: 700, height: 400 }, executionInstances: [{ status: 'success' } as CanvasExecution] }
 const w = mount(component, { props: { data } })
 expect(w.classes()).toContain('all-success')
 expect(w.get('[data-testid="node-execution-summary"]').text()).toContain('✓')
 w.unmount()
 const empty = mount(component, { props: { data: { ...data, executionInstances: [] } } })
 expect(empty.classes()).not.toContain('all-success'); empty.unmount()
})
it.each([WorkflowNode, LoopNode])('selects instances through an isolated keyboard-capable status button',async component=>{
 const onSelectExecution=vi.fn(),bubbled=vi.fn();const w=mount(component,{props:{data:{node:{...node,type:'loop'},loopBounds:{width:700,height:400},executionInstances:[{status:'failed'} as CanvasExecution],onSelectExecution}}});w.element.addEventListener('click',bubbled);const button=w.get('button[data-testid="node-execution-summary"]');expect(button.classes()).toContain('nodrag');expect(button.classes()).toContain('nopan');await button.trigger('click');expect(onSelectExecution).toHaveBeenCalledTimes(1);expect(bubbled).not.toHaveBeenCalled();w.unmount()
})
