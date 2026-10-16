// @vitest-environment happy-dom
import { expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import NodeConfigPanel from '@/views/workflow/panel/NodeConfigPanel.vue'
import WorkflowNode from '@/views/workflow/canvas/WorkflowNode.vue'
import LoopContainerNode from '@/views/workflow/canvas/LoopContainerNode.vue'
import type { CanvasExecution } from '@/workflow/v2RunOverlay'
vi.mock('@vue-flow/core', async original => ({ ...await original<typeof import('@vue-flow/core')>(), Handle: { template: '<span />' } }))
const node = { key: 'same', type: 'future_plugin', name: 'Same name', inputs: {}, config: {}, outputs: [], is_answer: false }
const instance = (run: string, execution: string, iteration: number, status: 'success' | 'failed'): CanvasExecution => ({ run_id: run, execution_id: execution, instance_id: `${run}:${execution}`, canvas_key: 'same', node_key: 'same', node_type: 'python', iteration_index: iteration, status, sub_run_id: 'child_run', parent_run_id: null, parent_node_key: null })
it('labels a new debugging request accurately instead of claiming it is a persisted previous run', async () => {
  const w = mount(NodeConfigPanel, { props: { node } })
  expect(w.get('[data-testid="open-node-debug"]').text()).toBe('临时调试')
  await w.get('[data-testid="open-node-debug"]').trigger('click')
  expect(w.emitted('update:activeTab')?.at(-1)).toEqual(['debug'])
  w.unmount()
})
it.each([WorkflowNode, LoopContainerNode])('shows distinct run/execution/iteration/child identities on the canvas', component => {
  const w = mount(component, { props: { data: { node, loopBounds: { width: 300, height: 200 }, executionInstances: [instance('run_a', 'exec1', 0, 'success'), instance('run_a', 'exec2', 1, 'failed'), instance('run_b', 'exec1', 0, 'success')] } } })
  const rows = w.findAll('[data-instance-id]')
  expect(rows.map(row => row.attributes('data-instance-id'))).toEqual(['run_a:exec1', 'run_a:exec2', 'run_b:exec1'])
  expect(rows[0]!.text()).toContain('exec1')
  expect(rows[0]!.text()).toContain('child_run')
  expect(rows[1]!.text()).toContain('failed')
  expect(rows[1]!.text()).toContain('1')
  w.unmount()
})
