import { describe, expect, it } from 'vitest'
import { renameNodeKey } from '@/workflow/v2Refs'
import { richWorkflow } from '../fixtures/workflow-v2'

describe('v2 node key rename', () => {
  it('rewrites graph, body, layout and nested valid references atomically', () => {
    const next = renameNodeKey(richWorkflow, 'fetch', 'source_2')
    expect(next.nodes[0].key).toBe('source_2')
    expect(next.entry_point).toBe('source_2')
    expect(next.edges.map((edge) => edge.source)).toEqual(['source_2', 'source_2', 'loop_a'])
    expect(next.edges[0].condition?.left).toEqual({ ref: ['nodes', 'source_2', 'outputs', 'answer'] })
    expect(next.nodes[0].inputs.nested).toEqual([{ ref: ['input', 'query', 'text'] }, '${nodes.source_2.outputs.answer} / $${nodes.fetch.outputs.answer}'])
    expect(next.nodes[1].config.items).toEqual({ ref: ['nodes', 'source_2', 'outputs', 'answer'] })
    expect(next.ui_layout.nodes).toHaveProperty('source_2')
    expect(next.ui_layout.nodes).not.toHaveProperty('fetch')
    expect(richWorkflow.nodes[0].key).toBe('fetch')
  })

  it('rewrites explicit loop body membership when member key changes', () => {
    const next = renameNodeKey(richWorkflow, 'body_a', 'body_b')
    expect(next.nodes[1].config.body).toEqual(['body_b'])
    expect(next.nodes[2].key).toBe('body_b')
  })

  it.each(['Bad-Key', 'loop_a', 'END', ''])('rejects invalid or duplicate key %s without mutation', (key) => {
    const before = structuredClone(richWorkflow)
    expect(() => renameNodeKey(richWorkflow, 'fetch', key)).toThrow()
    expect(richWorkflow).toEqual(before)
  })

  it('rejects an invalid ref leaf without changing the original document', () => {
    const bad = structuredClone(richWorkflow)
    bad.nodes[0].inputs.bad = { ref: [] }
    const before = structuredClone(bad)
    expect(() => renameNodeKey(bad, 'fetch', 'source_2')).toThrow()
    expect(bad).toEqual(before)
  })
})
