import type { FieldDefDTO } from '@/workflow/v2Model'
import type { WorkflowNodeType } from '@/api/workflow'

export interface PaletteItem {
  type: WorkflowNodeType
  label: string
  icon: string
}

export const PALETTE_ITEMS: PaletteItem[] = [
  { type: 'llm', label: 'LLM 节点', icon: '🤖' },
  { type: 'http', label: 'HTTP 节点', icon: '🌐' },
  { type: 'python', label: 'Python 节点', icon: '🐍' },
  { type: 'subworkflow', label: '子工作流节点', icon: '🧩' },
  { type: 'react', label: 'React Agent 节点', icon: '🔄' },
  { type: 'loop', label: 'Loop 节点', icon: '↻' },
]

// Defaults mirror the six registered backend config models (CONTRACT §4.8).
const llmConfig = {
  llm_type: 'openai', model_name: 'gpt-4o-mini', base_url: null, base_url_env: null,
  api_key_env: null, temperature: 0.7, max_tokens: null, top_p: null,
  max_retries: 3, retry_base_delay: 1, extra_params: {}, provider_ref: null,
}
export const DEFAULT_CONFIGS: Record<string, Record<string, unknown>> = {
  llm: { ...llmConfig },
  http: { timeout: 30, max_retries: 0, retry_base_delay: 1,
    retry_on_status: [429, 500, 502, 503, 504], mock_enabled: false,
    mock_responses: null, verify_ssl: false },
  python: { code: 'def main():\n    return {}', sandboxed: false },
  react: { ...llmConfig, max_iterations: 10, mcp_servers: [] },
  subworkflow: { workflow_id: '', version: null, inputs_mapping: {}, timeout: 600 },
  loop: { items: [], while: null, body: [], max_iterations: 100, exit_when: null,
    check_before_first: false, parallel: false, max_concurrency: 5, raise_on_max: false },
}
export const DEFAULT_INPUTS: Record<string, Record<string, unknown>> = {
  llm: { system_prompt: '', user_prompt: '' },
  http: { url: '', method: 'POST' }, python: {},
  react: { system_prompt: '', user_prompt: '', tools: [] }, loop: {}, subworkflow: {},
}
function field(key: string, type: FieldDefDTO['type'], fields: FieldDefDTO[] | null = null): FieldDefDTO {
  return { key, type, required: true, default: null, description: '', fields }
}
export const DEFAULT_OUTPUTS: Record<string, FieldDefDTO[]> = {
  llm: [field('response', 'str'), field('model', 'str'), field('tokens', 'object',
    [field('in', 'int'), field('out', 'int'), field('total', 'int')])],
  http: [field('status_code', 'int'), field('url', 'str'), field('response', 'json')],
  python: [], react: [field('result', 'str'), field('messages', 'list')],
  loop: [field('collected', 'list')], subworkflow: [],
}

export function nextNodeName(type: WorkflowNodeType, existingNames: string[]): string {
  const prefix = type
  const existingNumbers = existingNames
    .filter(name => name.startsWith(`${prefix}_`))
    .map(name => parseInt(name.split('_')[1], 10))
    .filter(n => !isNaN(n))

  let counter = 1
  while (existingNumbers.includes(counter)) {
    counter++
  }
  return `${prefix}_${counter}`
}
