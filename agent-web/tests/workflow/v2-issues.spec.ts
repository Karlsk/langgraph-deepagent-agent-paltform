import { expect, it } from 'vitest'
import * as issues from '@/workflow/v2Issues'
import { applyV2Graph, definitionToV2Graph } from '@/workflow/v2Graph'
import { richWorkflow } from '../fixtures/workflow-v2'
it.each(['nodes//config', 'nodes/-1/config', 'nodes/1.0/config', 'edges//condition'])('does not guess an invalid issue index %s', field => {
  const [issue] = issues.mapV2Issues([{ field, message: 'bad' }], richWorkflow)
  expect(issue.panel).toBe('workflow')
  expect(issue.nodeKey).toBeUndefined(); expect(issue.edgeId).toBeUndefined()
})
it('refuses a stale positional issue after declarations change', () => {
  const [issue] = issues.mapV2Issues([{ field: 'edges/1/condition/right', message: 'bad' }], richWorkflow)
  expect(issues.isCurrentV2Issue(issue, richWorkflow)).toBe(true)
  expect(issues.isCurrentV2Issue(issue, { ...richWorkflow, edges: [...richWorkflow.edges].reverse() })).toBe(false)
  expect(issues.isCurrentV2Issue(issue, { ...richWorkflow, workflow_id: 'other' })).toBe(false)
})
it('locates an overlapping graph edit at the conflicting node leaf', () => {
  const graph = definitionToV2Graph(richWorkflow)
  const current = structuredClone(richWorkflow); current.nodes[0].name = 'Document'
  graph.nodes[0].data!.node.name = 'Canvas'
  let field: unknown
  try { applyV2Graph(current, graph.nodes, graph.edges, graph.baseline) } catch (error) { field = (error as { field: string }).field }
  expect(field).toBe('nodes/0/name')
})
it.each(['delete', 'add', 'object'])('reports %s overlap without discarding either edited input', kind => {
  const initial = structuredClone(richWorkflow)
  const graph = definitionToV2Graph(initial)
  const current = structuredClone(initial)
  if (kind === 'delete') { delete (graph.nodes[0].data!.node.config.plugin_setting as Record<string, unknown>).count; (current.nodes[0].config.plugin_setting as Record<string, unknown>).count = 9 }
  if (kind === 'add') { graph.nodes[0].data!.node.config.new_field = 'Canvas'; current.nodes[0].config.new_field = 'Document' }
  if (kind === 'object') { (graph.nodes[0].data!.node.config.plugin_setting as Record<string, unknown>).enabled = false; current.nodes[0].config.plugin_setting = 'Document scalar' }
  expect(() => applyV2Graph(current, graph.nodes, graph.edges, graph.baseline)).toThrow(/concurrent/)
})
it('never resurrects a document-deleted node from an unchanged older projection', () => {
  const graph = definitionToV2Graph(richWorkflow)
  const current = structuredClone(richWorkflow)
  current.nodes = current.nodes.filter(node => node.key !== 'body_a')
  delete current.ui_layout.nodes!.body_a
  const next = applyV2Graph(current, graph.nodes, graph.edges, graph.baseline)
  expect(next.nodes.map(node => node.key)).toEqual(['fetch', 'loop_a'])
  expect(next.ui_layout.nodes?.body_a).toBeUndefined()
})
