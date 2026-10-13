import { describe, expect, it } from 'vitest'
import { planNodeDeletion } from '@/workflow/v2Deletion'
import { cloneWorkflow, createBlankWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'

describe('atomic document node deletion', () => {
  it('clears entry, edges, positions and output sources but retains refs and field drafts', () => {
    const original = cloneWorkflow(richWorkflow)
    original.ui_layout.outputs = [{ id: 'out', source: 'fetch', x: 5, y: 6, fields: [{ key: '', ref: ['nodes', 'fetch', 'outputs', 'answer'], description: '' }] }]
    const before = JSON.stringify(original)
    const plan = planNodeDeletion(original, ['fetch'], 'keep-members')
    expect(plan.deletedKeys).toEqual(['fetch'])
    expect(plan.nextDefinition.entry_point).toBe('')
    expect(plan.nextDefinition.edges.every(edge => edge.source !== 'fetch' && edge.target !== 'fetch')).toBe(true)
    expect(plan.nextDefinition.ui_layout.nodes).not.toHaveProperty('fetch')
    expect(plan.nextDefinition.ui_layout.outputs![0]).toEqual({ ...original.ui_layout.outputs[0], source: null })
    expect(plan.nextDefinition.nodes[1].inputs).toEqual(original.nodes[2].inputs)
    expect(plan.nextDefinition.outputs).toEqual(original.outputs)
    expect(plan.affectedPaths).toEqual(expect.arrayContaining(['nodes/0/config/items', 'nodes/1/inputs/prompt', 'ui_layout/outputs/0/fields/0/ref']))
    expect(JSON.stringify(original)).toBe(before)
  })
  it('deleting a body member updates the retained loop body', () => {
    const plan = planNodeDeletion(richWorkflow, ['body_a'], 'keep-members')
    expect(plan.nextDefinition.nodes.find(node => node.key === 'loop_a')!.config.body).toEqual([])
    expect(plan.deletedKeys).toEqual(['body_a'])
  })
  it.each(['keep-members', 'delete-members'] as const)('loop policy %s is explicit without invented bridging edges', policy => {
    const plan = planNodeDeletion(richWorkflow, ['loop_a'], policy)
    expect(plan.nextDefinition.nodes.some(node => node.key === 'body_a')).toBe(policy === 'keep-members')
    expect(plan.nextDefinition.edges).toEqual([])
  })
  it('supports an editable empty local document and ignores unknown deletion keys', () => {
    const plan = planNodeDeletion(richWorkflow, richWorkflow.nodes.map(node => node.key), 'keep-members')
    expect(plan.nextDefinition.nodes).toEqual([])
    expect(plan.nextDefinition.entry_point).toBe('')
    expect(plan.nextDefinition.edges).toEqual([])
    expect(planNodeDeletion(createBlankWorkflow('empty', 'task'), ['missing'], 'delete-members').deletedKeys).toEqual([])
  })
  it('does not report escaped template text as a live reference', () => {
    const definition = cloneWorkflow(richWorkflow)
    definition.nodes[2].inputs = { escaped: '$${nodes.fetch.outputs.answer}', nested: [{ ref: ['nodes', 'fetch', 'outputs', 'answer'] }], live: '${nodes.fetch.outputs.answer}' }
    const plan = planNodeDeletion(definition, ['fetch'], 'keep-members')
    expect(plan.affectedPaths).toContain('nodes/1/inputs/nested/0')
    expect(plan.affectedPaths).toContain('nodes/1/inputs/live')
    expect(plan.affectedPaths).not.toContain('nodes/1/inputs/escaped')
  })
})
