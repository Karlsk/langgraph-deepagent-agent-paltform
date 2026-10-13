import type { WorkflowNodeType } from '@/api/workflow'

export type PaletteCategoryId = 'model' | 'tools' | 'orchestration' | 'io'

export interface PaletteItem {
  type: WorkflowNodeType
  label: string
  icon: string
  description: string
  category: PaletteCategoryId
  keywords: string[]
}

/** 「添加节点」弹窗的选中结果：普通节点，或一个悬空输出节点。 */
export type NodePickerPick =
  | { kind: 'node'; type: WorkflowNodeType; position: { x: number; y: number } }
  | { kind: 'output'; position: { x: number; y: number } }

export const PALETTE_CATEGORIES: { id: PaletteCategoryId; label: string }[] = [
  { id: 'model', label: '语言模型' },
  { id: 'tools', label: '工具' },
  { id: 'orchestration', label: '流程编排' },
  { id: 'io', label: '输入输出' },
]

export const PALETTE_ITEMS: PaletteItem[] = [
  { type: 'llm', label: 'LLM', icon: '🤖', description: '调用大模型生成文本', category: 'model', keywords: ['大模型', 'llm', '语言模型', 'prompt'] },
  { type: 'react', label: 'React Agent', icon: '🔄', description: '带工具调用循环的智能体', category: 'model', keywords: ['agent', 'react', '智能体', '工具循环'] },
  { type: 'http', label: 'HTTP 请求', icon: '🌐', description: '调用外部 HTTP 接口', category: 'tools', keywords: ['http', '请求', '接口', 'api'] },
  { type: 'python', label: 'Python', icon: '🐍', description: '运行 Python 代码片段', category: 'tools', keywords: ['python', '代码', '脚本', 'py'] },
  { type: 'loop', label: 'Loop 循环', icon: '↻', description: '对列表迭代执行子图', category: 'orchestration', keywords: ['loop', '循环', '迭代', '遍历'] },
  { type: 'subworkflow', label: '子工作流', icon: '🧩', description: '嵌套调用另一个工作流', category: 'orchestration', keywords: ['subworkflow', '子工作流', '嵌套', '子流程'] },
]

/** 输出条目不是节点类型（后端没有 output 节点），单独声明，只出现在「输入输出」分类里。 */
export const OUTPUT_PALETTE_ITEM = {
  label: '输出', icon: '🏁', description: '声明一个终端输出节点（可多个）',
  keywords: ['输出', 'output', 'end', '结束', '终端'],
}
export const OUTPUT_PICKER_DISABLED_HINT = 'chat 是固定流式出口（answer），不声明输出字段'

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

/** 节点身份 key：前端生成的 uuid4，创建后不可变（后端 NODE_KEY_RE 双形态兼容）。 */
export function nextNodeKey(): string {
  return crypto.randomUUID()
}

/** 新节点默认显示名：面板类型 label + 计数，如「LLM 1」「HTTP 请求 2」。 */
export function nextNodeDisplayName(type: WorkflowNodeType, existingNames: string[]): string {
  const label = PALETTE_ITEMS.find(item => item.type === type)?.label ?? type
  const prefix = `${label} `
  const existingNumbers = existingNames
    .filter(name => name.startsWith(prefix))
    .map(name => parseInt(name.slice(prefix.length), 10))
    .filter(n => !isNaN(n))
  let counter = 1
  while (existingNumbers.includes(counter)) counter++
  return `${prefix}${counter}`
}
