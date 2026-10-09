import { describe, it, expect } from 'vitest'
import { projectAuditInstances } from '@/workflow/v2RunOverlay'
import type { WorkflowNodeAudit, WorkflowRunTreeRow } from '@/api/workflow'
const run = (id: string, parent: string | null, key: string | null): WorkflowRunTreeRow => ({ run_id: id, workflow_id: 'flow', workflow_version: 1, status: 'success', parent_run_id: parent, parent_node_key: key })
const node = (id: number, runId: string): WorkflowNodeAudit => ({ id, run_id: runId, node_key: 'same', node_type: 'python', status: 'success', iteration_index: null, sub_run_id: null })
describe('audit identity projection', () => {
  it('maps nested lineage to the correct root canvas caller without mutating input', () => {
    const nodes = [node(1, 'root'), node(2, 'child'), node(3, 'grandchild')]
    const before = JSON.stringify(nodes)
    const result = projectAuditInstances('root', [run('root', null, null), run('child', 'root', 'caller'), run('grandchild', 'child', 'nested')], nodes)
    expect(result.map(row => row.canvas_key)).toEqual(['same', 'caller', 'caller'])
    expect(result.map(row => row.instance_id)).toEqual(['root:1', 'child:2', 'grandchild:3'])
    expect(result.every(row => row.iteration_index === null)).toBe(true)
    expect(JSON.stringify(nodes)).toBe(before)
  })
  it('does not guess a canvas target from incomplete or cyclic ancestry', () => {
    const result = projectAuditInstances('root', [run('a', 'b', 'key'), run('b', 'a', 'key'), run('orphan', null, null)], [node(1, 'missing'), node(2, 'a'), node(3, 'orphan')])
    expect(result.every(row => row.canvas_key === null)).toBe(true)
  })
})
