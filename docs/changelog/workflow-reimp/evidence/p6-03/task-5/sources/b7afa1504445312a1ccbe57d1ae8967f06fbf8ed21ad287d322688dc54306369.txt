import type { WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

export const richWorkflow: WorkflowDefinitionV2DTO = {
  schema_version: '2', workflow_id: 'rich', kind: 'task', name: 'Rich', description: 'description',
  status: 'published', version: 7, entry_point: 'fetch',
  inputs: [{ key: 'query', type: 'object', required: true, default: { text: 'a' }, description: 'query', fields: [{ key: 'text', type: 'str', required: true, default: null, description: '' }] }],
  outputs: [{ key: 'answer', type: 'str', required: true, default: null, description: '' }],
  features: { memory: { enabled: false, strategy: 'window', window: 3 }, streaming: true, timeout: 30, allow_private_networks: false },
  config: { region: 'test' }, secrets: { token: { env: 'API_TOKEN', provider: null } },
  state: { rows: { type: 'list', default: [], reducer: 'add' } }, max_cycles: 8,
  nodes: [
    { key: 'fetch', type: 'future_plugin', name: 'Shared', inputs: { nested: [{ ref: ['input', 'query', 'text'] }, '${nodes.fetch.outputs.answer} / $${nodes.fetch.outputs.answer}'] }, config: { plugin_setting: { enabled: true, count: 2 } }, outputs: [{ key: 'answer', type: 'str', required: true, default: null, description: '' }], is_answer: false },
    { key: 'loop_a', type: 'loop', name: 'Shared', inputs: {}, config: { items: { ref: ['nodes', 'fetch', 'outputs', 'answer'] }, body: ['body_a'], parallel: false }, outputs: [], is_answer: false },
    { key: 'body_a', type: 'llm', name: 'Body', inputs: { prompt: '${nodes.fetch.outputs.answer}' }, config: {}, outputs: [], is_answer: false },
  ],
  edges: [
    { source: 'fetch', target: 'loop_a', condition: { op: 'eq', left: { ref: ['nodes', 'fetch', 'outputs', 'answer'] }, right: 'yes' }, label: 'yes' },
    { source: 'fetch', target: 'loop_a', condition: { op: 'ne', left: { ref: ['nodes', 'fetch', 'outputs', 'answer'] }, right: 'yes' }, label: 'no' },
    { source: 'loop_a', target: 'END', condition: null, label: 'end' },
  ],
  ui_layout: { nodes: { fetch: { x: 10, y: 20 }, loop_a: { x: 30, y: 40 }, body_a: { x: 50, y: 60 } }, zoom: 0.8 },
}
