import { describe, expect, it } from 'vitest'
import { reactive } from 'vue'
import { applyV2Graph, definitionToV2Graph } from '@/workflow/v2Graph'
import { richWorkflow } from '../fixtures/workflow-v2'

describe('v2 graph projection', () => {
  it('round trips every known field and keeps parallel edge identities distinct', () => {
    const graph = definitionToV2Graph(richWorkflow)
    expect(graph.nodes.map((node) => node.id)).toEqual(['fetch', 'loop_a', 'body_a', 'END'])
    expect(graph.edges[0].id).not.toBe(graph.edges[1].id)
    expect(graph.edges[0].data?.edge).toEqual(richWorkflow.edges[0])
    expect(applyV2Graph(richWorkflow, graph.nodes, graph.edges)).toEqual(richWorkflow)
  })

  it('projects a reactive editor document and applies reactive canvas data', () => {
    const document = reactive(structuredClone(richWorkflow))
    const graph = definitionToV2Graph(document)
    const reactiveNodes = reactive(graph.nodes as object) as typeof graph.nodes
    const reactiveEdges = reactive(graph.edges as object) as typeof graph.edges
    expect(applyV2Graph(document, reactiveNodes, reactiveEdges)).toEqual(richWorkflow)
  })

  it('changes name without changing key or references and updates only edited layout', () => {
    const graph = definitionToV2Graph(richWorkflow)
    const nodes = graph.nodes.map((node) => node.id === 'fetch'
      ? { ...node, data: { ...node.data, node: { ...node.data!.node, name: 'Renamed' } }, position: { x: 111, y: 222 } }
      : node)
    const next = applyV2Graph(richWorkflow, nodes, graph.edges)
    expect(next.nodes[0]).toMatchObject({ key: 'fetch', name: 'Renamed' })
    expect(next.entry_point).toBe('fetch')
    expect(next.edges).toEqual(richWorkflow.edges)
    expect(next.ui_layout).toEqual({ nodes: { ...richWorkflow.ui_layout.nodes, fetch: { x: 111, y: 222 } }, zoom: 0.8 })
    expect(richWorkflow.nodes[0].name).toBe('Shared')
  })

  it('keeps document edits made after projection when the canvas did not edit that field', () => {
    const graph = definitionToV2Graph(richWorkflow)
    const current = structuredClone(richWorkflow)
    current.nodes[0].config.plugin_setting = { enabled: false, count: 3 }
    current.name = 'Updated metadata'
    current.ui_layout.nodes!.fetch = { x: 99, y: 101 }
    const next = applyV2Graph(current, graph.nodes, graph.edges)
    expect(next.nodes[0].config.plugin_setting).toEqual({ enabled: false, count: 3 })
    expect(next.name).toBe('Updated metadata')
    expect(next.ui_layout.nodes?.fetch).toEqual({ x: 99, y: 101 })
  })

  it('preserves legal layout entries and node-position metadata while moving a node', () => {
    const current = structuredClone(richWorkflow)
    current.ui_layout.nodes!.END = { x: 400, y: 500 }
    current.ui_layout.nodes!.fetch = Object.assign({ x: 10, y: 20 }, { color: 'violet' })
    const graph = definitionToV2Graph(current)
    const moved = graph.nodes.map((node) => node.id === 'fetch'
      ? { ...node, position: { x: 100, y: 200 } }
      : node)
    const next = applyV2Graph(current, moved, graph.edges)
    expect(next.ui_layout.nodes?.END).toEqual({ x: 400, y: 500 })
    expect(next.ui_layout.nodes?.fetch).toEqual({ x: 100, y: 200, color: 'violet' })
  })

  it('merges a changed nested canvas leaf and deletion without losing later sibling edits', () => {
    const graph = definitionToV2Graph(richWorkflow)
    const current = structuredClone(richWorkflow)
    current.nodes[0].config.plugin_setting = { enabled: true, count: 9, later: 'keep' }
    const changed = graph.nodes.map((node) => node.id === 'fetch'
      ? { ...node, data: { ...node.data, node: {
        ...node.data!.node,
        config: { ...node.data!.node.config, plugin_setting: { enabled: false, count: 2 } },
      } } }
      : node)
    const next = applyV2Graph(current, changed, graph.edges)
    expect(next.nodes[0].config.plugin_setting).toEqual({ enabled: false, count: 9, later: 'keep' })

    const deleted = graph.nodes.map((node) => node.id === 'fetch'
      ? { ...node, data: { ...node.data, node: {
        ...node.data!.node,
        config: { ...node.data!.node.config, plugin_setting: { enabled: true } },
      } } }
      : node)
    // Delete an unchanged leaf while retaining the independent document-only sibling.
    const nonOverlapping = structuredClone(current)
    ;(nonOverlapping.nodes[0].config.plugin_setting as Record<string, unknown>).count = 2
    const afterDelete = applyV2Graph(nonOverlapping, deleted, graph.edges)
    expect(afterDelete.nodes[0].config.plugin_setting).toEqual({ enabled: true, later: 'keep' })
  })

  it('merges reordered key-bearing outputs by key while preserving a later description edit', () => {
    const baseline = structuredClone(richWorkflow)
    baseline.nodes[0].outputs = [
      { key: 'a', type: 'str', required: true, default: null, description: 'A' },
      { key: 'b', type: 'str', required: true, default: null, description: 'B' },
    ]
    const graph = definitionToV2Graph(baseline)
    const current = structuredClone(baseline)
    current.nodes[0].outputs[0].description = 'A edited later'
    const reordered = graph.nodes.map((node) => node.id === 'fetch'
      ? { ...node, data: { ...node.data!, node: { ...node.data!.node, outputs: [node.data!.node.outputs[1], node.data!.node.outputs[0]] } } }
      : node)
    const next = applyV2Graph(current, reordered, graph.edges, graph.baseline)
    expect(next.nodes[0].outputs.map((field) => field.key)).toEqual(['b', 'a'])
    expect(next.nodes[0].outputs[1].description).toBe('A edited later')
  })

  it.each([
    { insertionIndex: 0, expected: ['new_field', 'a', 'b', 'later'] },
    { insertionIndex: 1, expected: ['a', 'new_field', 'b', 'later'] },
  ])('keeps a keyed field inserted at index $insertionIndex in canvas order', ({ insertionIndex, expected }) => {
    const baseline = structuredClone(richWorkflow)
    baseline.nodes[0].outputs = [
      { key: 'a', type: 'str', required: true, default: null, description: 'A' },
      { key: 'b', type: 'str', required: true, default: null, description: 'B' },
    ]
    const graph = definitionToV2Graph(baseline)
    const current = structuredClone(baseline)
    current.nodes[0].outputs[0].description = 'A edited later'
    current.nodes[0].outputs.push({ key: 'later', type: 'str', required: true, default: null, description: 'Later' })
    const added = { key: 'new_field', type: 'str' as const, required: true, default: null, description: 'New' }
    const nodes = graph.nodes.map((node) => node.id === 'fetch'
      ? { ...node, data: { ...node.data!, node: {
        ...node.data!.node,
        outputs: [
          ...node.data!.node.outputs.slice(0, insertionIndex),
          added,
          ...node.data!.node.outputs.slice(insertionIndex),
        ],
      } } }
      : node)
    const next = applyV2Graph(current, nodes, graph.edges, graph.baseline)
    expect(next.nodes[0].outputs.map((field) => field.key)).toEqual(expected)
    expect(next.nodes[0].outputs.find((field) => field.key === 'a')?.description).toBe('A edited later')
    expect(next.nodes[0].outputs.find((field) => field.key === 'later')?.description).toBe('Later')
  })

  it.each([
    { currentKeys: ['later', 'a', 'b'], canvasKeys: ['a', 'b', 'new_field'], expected: ['later', 'a', 'b', 'new_field'] },
    { currentKeys: ['a', 'later', 'b'], canvasKeys: ['a', 'new_field', 'b'], expected: ['a', 'new_field', 'later', 'b'] },
  ])('merges independent keyed insertions: $currentKeys / $canvasKeys', ({ currentKeys, canvasKeys, expected }) => {
    const baseline = structuredClone(richWorkflow)
    const field = (key: string) => ({ key, type: 'str' as const, required: true, default: null, description: key })
    baseline.nodes[0].outputs = ['a', 'b'].map(field)
    const graph = definitionToV2Graph(baseline)
    const current = structuredClone(baseline)
    current.nodes[0].outputs = currentKeys.map(field)
    current.nodes[0].outputs.find((item) => item.key === 'a')!.description = 'Later description'
    graph.nodes[0].data!.node.outputs = canvasKeys.map(field)
    graph.nodes[0].data!.node.outputs.find((item) => item.key === 'a')!.required = false
    const untouched = structuredClone(current)
    const canvasUntouched = structuredClone(graph.nodes)
    const next = applyV2Graph(current, graph.nodes, graph.edges, graph.baseline)
    expect(next.nodes[0].outputs.map((item) => item.key)).toEqual(expected)
    expect(next.nodes[0].outputs.find((item) => item.key === 'a')).toMatchObject({ required: false, description: 'Later description' })
    expect(next.nodes[0].outputs.find((item) => item.key === 'later')).toEqual(field('later'))
    expect(next.nodes[0].outputs.find((item) => item.key === 'new_field')).toEqual(field('new_field'))
    expect(current).toEqual(untouched)
    expect(graph.nodes).toEqual(canvasUntouched)
  })

  it.each([
    { currentKeys: ['b', 'a'], canvasKeys: ['new_field', 'a', 'b'] },
    { currentKeys: ['b', 'a'], canvasKeys: ['a', 'new_field', 'b'] },
    { currentKeys: ['b', 'a', 'c'], canvasKeys: ['a', 'c', 'b'] },
    { currentKeys: ['a', 'later', 'b'], canvasKeys: ['b', 'a'] },
  ])('rejects incompatible concurrent field order: $currentKeys / $canvasKeys', ({ currentKeys, canvasKeys }) => {
    const baseline = structuredClone(richWorkflow)
    const field = (key: string) => ({ key, type: 'str' as const, required: true, default: null, description: key })
    baseline.nodes[0].outputs = (currentKeys.includes('c') ? ['a', 'b', 'c'] : ['a', 'b']).map(field)
    const graph = definitionToV2Graph(baseline)
    const current = structuredClone(baseline)
    current.nodes[0].outputs = currentKeys.map(field)
    graph.nodes[0].data!.node.outputs = canvasKeys.map(field)
    const untouched = structuredClone(current)
    expect(() => applyV2Graph(current, graph.nodes, graph.edges, graph.baseline)).toThrow('concurrent_array_edit')
    expect(current).toEqual(untouched)
    expect(graph.nodes[0].data!.node.outputs.map((item) => item.key)).toEqual(canvasKeys)
  })

  it.each([
    { canvasKeys: ['new_field', 'b', 'a'], expected: ['new_field', 'b', 'a'] },
    { canvasKeys: ['a', 'b'], expected: ['b', 'a'] },
    { canvasKeys: ['new_field', 'a'], expected: ['new_field', 'a'] },
  ])('preserves compatible field orders with canvas $canvasKeys', ({ canvasKeys, expected }) => {
    const baseline = structuredClone(richWorkflow)
    const field = (key: string) => ({ key, type: 'str' as const, required: true, default: null, description: key })
    baseline.nodes[0].outputs = ['a', 'b'].map(field)
    const graph = definitionToV2Graph(baseline)
    const current = structuredClone(baseline)
    current.nodes[0].outputs = ['b', 'a'].map(field)
    current.nodes[0].outputs[1].description = 'Later description'
    graph.nodes[0].data!.node.outputs = canvasKeys.map(field)
    graph.nodes[0].data!.node.outputs.find((item) => item.key === 'a')!.required = false
    const next = applyV2Graph(current, graph.nodes, graph.edges, graph.baseline)
    expect(next.nodes[0].outputs.map((item) => item.key)).toEqual(expected)
    expect(next.nodes[0].outputs.find((item) => item.key === 'a')).toMatchObject({ required: false, description: 'Later description' })
  })

  it('preserves document edge reorder and each parallel condition when canvas is unchanged', () => {
    const graph = definitionToV2Graph(richWorkflow)
    const current = structuredClone(richWorkflow)
    current.edges = [current.edges[1], current.edges[2], current.edges[0]]
    const next = applyV2Graph(current, graph.nodes, graph.edges)
    expect(next.edges).toEqual(current.edges)
    expect(next.edges[0].label).toBe('no')
    expect(next.edges[2].condition?.op).toBe('eq')
  })

  it('applies an edge condition edit to the correct reordered edge and keeps a later label edit', () => {
    const graph = definitionToV2Graph(richWorkflow)
    const current = structuredClone(richWorkflow)
    current.edges = [current.edges[1], current.edges[2], current.edges[0]]
    current.edges[2].label = 'later label'
    const edited = graph.edges.map((edge) => edge.id === 'v2-edge-0'
      ? { ...edge, data: { ...edge.data!, edge: { ...edge.data!.edge, condition: { op: 'contains' as const, left: 'a', right: 'b' } } } }
      : edge)
    const next = applyV2Graph(current, graph.nodes, edited)
    expect(next.edges[0]).toEqual(current.edges[0])
    expect(next.edges[2]).toMatchObject({ label: 'later label', condition: { op: 'contains', left: 'a', right: 'b' } })
  })

  it('rejects editing a projected edge when a later identical edge makes identity ambiguous', () => {
    const graph = definitionToV2Graph(richWorkflow)
    const current = structuredClone(richWorkflow)
    current.edges.push(structuredClone(current.edges[0]))
    const edited = graph.edges.map((edge) => edge.id === 'v2-edge-0'
      ? { ...edge, data: { ...edge.data!, edge: { ...edge.data!.edge, label: 'changed' } } }
      : edge)
    expect(() => applyV2Graph(current, graph.nodes, edited, graph.baseline)).toThrow('ambiguous_edge_identity')
    expect(current.edges[3]).toEqual(richWorkflow.edges[0])
  })

  it('removes every edge when the canvas explicitly clears the edge list', () => {
    const graph = definitionToV2Graph(richWorkflow)
    expect(applyV2Graph(richWorkflow, graph.nodes, [], graph.baseline).edges).toEqual([])
    expect(() => applyV2Graph(richWorkflow, graph.nodes, [])).toThrow('missing_graph_baseline')
  })

  it('preserves a later document-only edge when all projected edges are deleted', () => {
    const graph = definitionToV2Graph(richWorkflow)
    const current = structuredClone(richWorkflow)
    const later = { source: 'body_a', target: 'END', condition: null, label: 'later' }
    current.edges.push(later)
    expect(applyV2Graph(current, graph.nodes, [], graph.baseline).edges).toEqual([later])
    expect(() => applyV2Graph(current, graph.nodes, [])).toThrow('missing_graph_baseline')
  })

  it('uses baseline when a new canvas edge precedes surviving projected edges', () => {
    const graph = definitionToV2Graph(richWorkflow)
    const added = { source: 'body_a', target: 'END', condition: null, label: 'new' }
    const newEdge = { id: 'new-edge', source: added.source, target: added.target, data: { edge: added } }
    const next = applyV2Graph(richWorkflow, graph.nodes, [newEdge, ...graph.edges.slice(1)], graph.baseline)
    expect(next.edges).toEqual([...richWorkflow.edges.slice(1), added])
    expect(applyV2Graph(richWorkflow, graph.nodes, [newEdge, ...graph.edges.slice(1)]).edges).toEqual(next.edges)
  })

  it('removes only the deleted node layout and keeps unrelated layout metadata', () => {
    const current = structuredClone(richWorkflow)
    current.ui_layout.nodes!.END = { x: 400, y: 500 }
    const graph = definitionToV2Graph(current)
    const next = applyV2Graph(current, graph.nodes.filter((node) => node.id !== 'body_a'), graph.edges)
    expect(next.nodes.map((node) => node.key)).toEqual(['fetch', 'loop_a'])
    expect(next.ui_layout.nodes).not.toHaveProperty('body_a')
    expect(next.ui_layout.nodes?.END).toEqual({ x: 400, y: 500 })
  })

  it('preserves a node added to the source document after canvas projection', () => {
    const graph = definitionToV2Graph(richWorkflow)
    const current = structuredClone(richWorkflow)
    current.nodes.push({ key: 'later', type: 'future_plugin', name: 'Later', inputs: {}, config: { feature: true }, outputs: [], is_answer: false })
    current.ui_layout.nodes!.later = { x: 700, y: 800 }
    const next = applyV2Graph(current, graph.nodes, graph.edges)
    expect(next.nodes.at(-1)).toEqual(current.nodes.at(-1))
    expect(next.ui_layout.nodes?.later).toEqual({ x: 700, y: 800 })
  })

  it('preserves a later document-only node when every projected node is removed', () => {
    const graph = definitionToV2Graph(richWorkflow)
    const current = structuredClone(richWorkflow)
    const later = { key: 'later', type: 'future_plugin', name: 'Later', inputs: {}, config: {}, outputs: [], is_answer: false }
    current.nodes.push(later)
    current.ui_layout.nodes!.later = { x: 700, y: 800 }
    const noRealNodes = graph.nodes.filter((node) => node.id === 'END')
    const next = applyV2Graph(current, noRealNodes, graph.edges, graph.baseline)
    expect(next.nodes).toEqual([later])
    expect(next.ui_layout.nodes?.later).toEqual({ x: 700, y: 800 })
    expect(() => applyV2Graph(current, noRealNodes, graph.edges)).toThrow('missing_graph_baseline')
  })
})

describe('duplicate edge deletion provenance', () => {
  it.each([
    { conditional: false, removed: 0 }, { conditional: false, removed: 1 },
    { conditional: true, removed: 0 }, { conditional: true, removed: 1 },
  ])('deletes duplicate $removed (conditional=$conditional) using unchanged baseline identities', ({ conditional, removed }) => {
    const definition = structuredClone(richWorkflow)
    const duplicate = { ...definition.edges[0], condition: conditional ? definition.edges[0].condition : null }
    definition.edges = [structuredClone(duplicate), structuredClone(duplicate), definition.edges[2]]
    const graph = definitionToV2Graph(definition)
    const retained = graph.edges.filter((_, index) => index !== removed)
    const untouched = structuredClone(definition)
    const next = applyV2Graph(definition, graph.nodes, retained, graph.baseline)
    expect(next.edges).toEqual([duplicate, definition.edges[2]])
    expect(definition).toEqual(untouched)
    expect(retained[0].data?.originalIndex).toBe(removed === 0 ? 1 : 0)
  })

  it.each([0, 1])('deletes same-endpoint condition edge %s without deleting its sibling', removed => {
    const graph = definitionToV2Graph(richWorkflow)
    expect(applyV2Graph(richWorkflow, graph.nodes, graph.edges.filter((_, i) => i !== removed), graph.baseline).edges)
      .toEqual(richWorkflow.edges.filter((_, i) => i !== removed))
  })

  it('rejects ambiguous duplicate deletion after a concurrent edge insertion', () => {
    const definition = structuredClone(richWorkflow)
    definition.edges = [definition.edges[0], structuredClone(definition.edges[0])]
    const graph = definitionToV2Graph(definition)
    const current = structuredClone(definition)
    current.edges.unshift(structuredClone(current.edges[0]))
    expect(() => applyV2Graph(current, graph.nodes, graph.edges.slice(1), graph.baseline)).toThrow('ambiguous_edge_identity')
    expect(current.edges).toHaveLength(3)
  })
})
it.each([0, 1.5, 99])('rejects invalid or reused unchanged-array provenance index %s', index => {
  const graph = definitionToV2Graph(richWorkflow)
  graph.edges[1].data!.originalIndex = index
  graph.edges[0].data!.edge.label = 'edited'
  expect(() => applyV2Graph(richWorkflow, graph.nodes, graph.edges, graph.baseline)).toThrow('ambiguous_edge_identity')
})
it('deletes every exact duplicate with an explicit baseline and preserves unrelated metadata edits', () => {
  const original = structuredClone(richWorkflow)
  original.edges = [original.edges[0], structuredClone(original.edges[0])]
  const graph = definitionToV2Graph(original)
  const current = { ...original, description: 'new metadata' }
  const next = applyV2Graph(current, graph.nodes, [], graph.baseline)
  expect(next.edges).toEqual([])
  expect(next.description).toBe('new metadata')
})

it('rejects overlapping scalar edits while keeping independent sibling changes mergeable', () => {
  const graph = definitionToV2Graph(richWorkflow)
  const current = structuredClone(richWorkflow)
  current.nodes[0].name = 'Document rename'
  graph.nodes[0].data!.node.name = 'Canvas rename'
  expect(() => applyV2Graph(current, graph.nodes, graph.edges, graph.baseline)).toThrow(/concurrent/)
  expect(current.nodes[0].name).toBe('Document rename')
  expect(graph.nodes[0].data!.node.name).toBe('Canvas rename')
})
