import { expect, it } from 'vitest'
import { reorderSourceBranches } from '@/workflow/branchEdits'
import { richWorkflow } from '../fixtures/workflow-v2'

it('reorders selected declaration slots while preserving identical duplicates and other sources', () => {
  const original = structuredClone(richWorkflow)
  original.edges = [original.edges[0]!, original.edges[2]!, original.edges[1]!, structuredClone(original.edges[0]!)]
  const next = reorderSourceBranches(original, 'fetch', [2, 3, 0])
  expect(next.edges.map(e => e.label)).toEqual(['no', 'end', 'yes', 'yes'])
  expect(next.edges).toHaveLength(4)
  expect(next.edges[1]).toEqual(original.edges[1])
  next.edges[0]!.condition!.left = false
  expect(original.edges[2]!.condition!.left).toEqual({ ref: ['nodes', 'fetch', 'outputs', 'answer'] })
})
it.each([{ order: [0] }, { order: [0, 0] }, { order: [0, 2] }, { order: [1, -1] }, { order: [0, 1.5] }])('refuses an incomplete, duplicated, foreign or invalid declaration order %j', ({ order }) => {
  const untouched = structuredClone(richWorkflow)
  expect(() => reorderSourceBranches(richWorkflow, 'fetch', order)).toThrow(/stale/)
  expect(richWorkflow).toEqual(untouched)
})
