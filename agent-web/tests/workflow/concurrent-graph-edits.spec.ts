import { expect, it, vi } from 'vitest'
import { useWorkflowDesignerV2 } from '@/composables/useWorkflowDesignerV2'
import { applyV2Graph, definitionToV2Graph } from '@/workflow/v2Graph'
import { cloneWorkflow, type EdgeV2DTO } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'

vi.mock('@/api/workflow', () => ({ getWorkflow: vi.fn(async () => structuredClone(richWorkflow)) }))
vi.mock('@/utils/notify', () => ({ notifySuccess: vi.fn() }))

it.each<{ change: string; patch: Partial<EdgeV2DTO> }>([
  { change: 'label', patch: { label: 'Newer label' } },
  { change: 'condition', patch: { condition: { op: 'eq', left: true, right: false } } },
  { change: 'target', patch: { target: 'END' } },
])('rejects stale edge deletion after a newer $change edit', ({ patch }) => {
  const base = cloneWorkflow(richWorkflow)
  const graph = definitionToV2Graph(base)
  const current = cloneWorkflow(base)
  current.edges[0] = { ...current.edges[0], ...patch }
  const before = cloneWorkflow(current)

  expect(() => applyV2Graph(current, graph.nodes, graph.edges.slice(1), graph.baseline))
    .toThrowError(expect.objectContaining({ field: 'edges/0' }))
  expect(current).toEqual(before)
})

it.each([
  { change: 'scalar replacement', value: 'Newer literal' },
  { change: 'null replacement', value: null },
  { change: 'array replacement', value: [7] },
  { change: 'parent deletion', value: undefined },
])('rejects stale nested additions after $change', ({ value }) => {
  const base = cloneWorkflow(richWorkflow)
  base.nodes[0].inputs = { payload: { x: 1 } }
  const graph = definitionToV2Graph(base)
  const current = cloneWorkflow(base)
  if (value === undefined) delete current.nodes[0].inputs.payload
  else current.nodes[0].inputs.payload = value
  graph.nodes[0].data!.node.inputs = { payload: { x: 1, y: 2 } }
  const before = cloneWorkflow(current)

  expect(() => applyV2Graph(current, graph.nodes, graph.edges, graph.baseline))
    .toThrowError(expect.objectContaining({ field: 'nodes/0/inputs/payload' }))
  expect(current).toEqual(before)
})

it('preserves the newer condition and locates a stale edge deletion through the coordinator', async () => {
  const state = useWorkflowDesignerV2()
  await state.load('rich')
  const oldEdges = state.edges.value.slice(1)
  const current = cloneWorkflow(state.definition.value!)
  current.edges[0].condition!.right = 'Newer condition'
  state.updateDefinition(current)
  const revision = state.revision.value

  state.updateEdges(oldEdges)

  expect(state.graphConflict.value).toBe(true)
  expect(state.canSave.value).toBe(false)
  expect(state.revision.value).toBe(revision)
  expect(state.definition.value).toEqual(current)
  expect(state.edges.value).toEqual(oldEdges)
  expect(state.fieldIssues.value[0]).toMatchObject({ field: 'edges/0', panel: 'edge', edgeId: 'v2-edge-0' })
})

it('preserves the newer parent literal and locates a stale nested edit through the coordinator', async () => {
  const state = useWorkflowDesignerV2()
  await state.load('rich')
  const base = cloneWorkflow(state.definition.value!)
  base.nodes[0].inputs = { payload: { x: 1 } }
  state.updateDefinition(base)
  const oldNodes = structuredClone(state.nodes.value)
  oldNodes[0].data!.node.inputs = { payload: { x: 1, y: 2 } }
  const current = cloneWorkflow(state.definition.value!)
  current.nodes[0].inputs.payload = 'Newer whole-value literal'
  state.updateDefinition(current)
  const revision = state.revision.value

  state.updateNodes(oldNodes)

  expect(state.graphConflict.value).toBe(true)
  expect(state.canSave.value).toBe(false)
  expect(state.revision.value).toBe(revision)
  expect(state.definition.value).toEqual(current)
  expect(state.nodes.value).toEqual(oldNodes)
  expect(state.fieldIssues.value[0]).toMatchObject({ field: 'nodes/0/inputs/payload', panel: 'node', nodeKey: 'fetch' })
})

it('deletes an unchanged edge while preserving a document-only edge', () => {
  const base = cloneWorkflow(richWorkflow)
  const graph = definitionToV2Graph(base)
  const current = cloneWorkflow(base)
  const added = { source: 'body_a', target: 'END', condition: null, label: 'New edge' }
  current.edges.push(added)

  expect(applyV2Graph(current, graph.nodes, graph.edges.slice(1), graph.baseline).edges)
    .toEqual([base.edges[1], base.edges[2], added])
})

it('merges independent nested changes instead of rejecting the whole object', () => {
  const base = cloneWorkflow(richWorkflow)
  base.nodes[0].inputs = { payload: { x: 1, y: 2 } }
  const graph = definitionToV2Graph(base)
  const current = cloneWorkflow(base)
  current.nodes[0].inputs.payload = { x: 1, y: 3 }
  graph.nodes[0].data!.node.inputs = { payload: { x: 2, y: 2 } }

  expect(applyV2Graph(current, graph.nodes, graph.edges, graph.baseline).nodes[0].inputs.payload)
    .toEqual({ x: 2, y: 3 })
})

it('accepts identical nested changes from both sources', () => {
  const base = cloneWorkflow(richWorkflow)
  base.nodes[0].inputs = { payload: { x: 1 } }
  const graph = definitionToV2Graph(base)
  const current = cloneWorkflow(base)
  current.nodes[0].inputs.payload = { x: 1, y: 2 }
  graph.nodes[0].data!.node.inputs = { payload: { x: 1, y: 2 } }

  expect(applyV2Graph(current, graph.nodes, graph.edges, graph.baseline).nodes[0].inputs.payload)
    .toEqual({ x: 1, y: 2 })
})

it('does not resurrect a newer parent deletion when its canvas value is unchanged', () => {
  const base = cloneWorkflow(richWorkflow)
  base.nodes[0].inputs = { payload: { x: 1 } }
  const graph = definitionToV2Graph(base)
  const current = cloneWorkflow(base)
  delete current.nodes[0].inputs.payload

  expect(applyV2Graph(current, graph.nodes, graph.edges, graph.baseline).nodes[0].inputs)
    .toEqual({})
})
