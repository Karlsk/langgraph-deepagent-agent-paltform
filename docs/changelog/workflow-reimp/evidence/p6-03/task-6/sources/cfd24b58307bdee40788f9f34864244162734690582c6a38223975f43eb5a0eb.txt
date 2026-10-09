import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from './workflow-v2'
import type { SnippetDocumentDTO, SnippetExportResponseDTO, SnippetPrepareResponseDTO } from '@/workflow/v2Snippet'

export const snippetLimits = { request_bytes: 4194304, response_bytes: 4194304, nodes: 512, graph_nodes: 2048, graph_edges: 8192, json_depth: 64 }
export function document(): SnippetDocumentDTO {
  const node = cloneWorkflow(richWorkflow).nodes[0]
  node.key = 'copied'
  node.inputs = { prompt: { ref: ['input', 'query', 'text'] } }
  node.outputs = [{ key: 'absent', type: 'str', required: false, description: '' }, { key: 'null_value', type: 'json', required: false, default: null, description: '' }]
  return { format: 'workflow-snippet', snippet_version: 1, schema_version: '2', source: { workflow_id: 'source', kind: 'task' }, nodes: [node], edges: [], layout: { copied: { x: 10, y: 20, color: 'opaque' } }, dependencies: [{ path: ['input', 'query', 'text'], type: 'str', fields: null, uses: [['nodes', '0', 'inputs', 'prompt']] }] }
}
export function exported(): SnippetExportResponseDTO {
  return { snippet: document(), selected_node_keys: ['fetch'], expanded_node_keys: ['fetch', 'loop_a', 'body_a'], omitted_edges: [{ source: 'loop_a', target: 'END', label: 'end', has_condition: false }], warnings: [{ code: 'SUBWORKFLOW_VERSION_PINNED', field: 'nodes/0/config/version', message: 'pin fixed' }], limits: snippetLimits }
}
export function prepared(ready = true): SnippetPrepareResponseDTO {
  const doc = document()
  return { ready_to_apply: ready, prepared: ready ? { nodes: doc.nodes, edges: doc.edges, layout: doc.layout } : null, key_mapping: { copied: 'copied' }, requirements: doc.dependencies, variables: [{ path: ['input', 'query', 'text'], type: 'str', fields: null, scope: 'global', loop_key: null }], remaining_dependencies: ready ? [] : [['input', 'query', 'text']], blocking_issues: ready ? [] : [{ code: 'SNIPPET_BINDING_MISSING', field: 'bindings', message: 'explicit binding required' }], draft_issues: [{ code: 'REF_NOT_GUARANTEED', field: 'nodes/3/inputs/prompt', message: 'connect manually' }], warnings: [], target_hash: 'a'.repeat(64), snippet_hash: 'b'.repeat(64), limits: snippetLimits }
}
