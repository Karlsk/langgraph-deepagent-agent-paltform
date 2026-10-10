import { describe, expect, it } from 'vitest'
import { reactive } from 'vue'
import { createBlankWorkflow, cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'


describe('v2 workflow model', () => {
  it('creates a v2 draft with independent mutable fields', () => {
    const draft = createBlankWorkflow('new_flow', 'chat')
    expect(draft).toMatchObject({ schema_version: '2', workflow_id: 'new_flow', kind: 'chat', status: 'draft', version: 1, nodes: [], edges: [] })
    expect(draft).not.toHaveProperty('state_schema')
    draft.features.timeout = 4
    expect(createBlankWorkflow('second', 'task').features.timeout).toBe(600)
  })

  it('clones nested plugin, field and layout data without sharing references', () => {
    const copy = cloneWorkflow(richWorkflow)
    expect(copy).toEqual(richWorkflow)
    ;(copy.nodes[0].config.plugin_setting as { count: number }).count = 9
    expect((richWorkflow.nodes[0].config.plugin_setting as { count: number }).count).toBe(2)
  })

  it('clones a reactive editor document', () => {
    expect(cloneWorkflow(reactive(richWorkflow))).toEqual(richWorkflow)
  })
})
