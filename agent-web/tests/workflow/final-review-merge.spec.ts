import { expect, it } from 'vitest'
import { documentStructureIssue } from '@/workflow/editorDocument'
import { applyV2Graph, definitionToV2Graph } from '@/workflow/v2Graph'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
it('opaque LLM metadata must not be treated as an executable reference', () => {
 const def = cloneWorkflow(richWorkflow)
 def.nodes[2].config = { extra_params: { metadata: { ref: 'ticket-42' } } }
 expect(documentStructureIssue(def)).toBeNull()
})
it('field deletion conflicting with newer field description must not silently drop the field', () => {
 const base = cloneWorkflow(richWorkflow); const graph = definitionToV2Graph(base)
 const current = cloneWorkflow(base); current.nodes[0].outputs[0].description = 'New field description'
 graph.nodes[0].data!.node.outputs = []
 expect(() => applyV2Graph(current, graph.nodes, graph.edges, graph.baseline)).toThrow()
})
it('simultaneous edits to the same layout position must conflict', () => {
 const base = cloneWorkflow(richWorkflow); const graph = definitionToV2Graph(base)
 const current = cloneWorkflow(base); current.ui_layout.nodes!.fetch = { x: 600, y: 700 }
 graph.nodes[0].position = { x: 80, y: 90 }
 expect(() => applyV2Graph(current, graph.nodes, graph.edges, graph.baseline)).toThrow()
})
it('a stale position edit must preserve the current node declaration order', () => {
 const base = cloneWorkflow(richWorkflow); const graph = definitionToV2Graph(base)
 const current = cloneWorkflow(base); current.nodes.reverse()
 graph.nodes[0].position = { x: 80, y: 90 }
 expect(applyV2Graph(current, graph.nodes, graph.edges, graph.baseline).nodes.map(n => n.key)).toEqual(current.nodes.map(n => n.key))
})
