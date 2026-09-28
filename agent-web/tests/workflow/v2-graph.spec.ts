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
})
