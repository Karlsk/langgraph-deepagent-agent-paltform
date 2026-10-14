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

/** 「添加节点」弹窗的选中结果：普通节点，或正式结果节点。 */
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

/** 正式output节点在输入输出分类展示，仅task允许。 */
export const OUTPUT_PALETTE_ITEM = {
  label: '输出', icon: '🏁', description: '绑定并返回任务结果',
  keywords: ['输出', 'output', 'end', '结束', '终端'],
}
export const OUTPUT_PICKER_DISABLED_HINT = 'chat 是固定流式出口（answer），不声明输出字段'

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
  const label = type === 'output' ? '结果' : PALETTE_ITEMS.find(item => item.type === type)?.label ?? type
  const prefix = `${label} `
  const existingNumbers = existingNames
    .filter(name => name.startsWith(prefix))
    .map(name => parseInt(name.slice(prefix.length), 10))
    .filter(n => !isNaN(n))
  let counter = 1
  while (existingNumbers.includes(counter)) counter++
  return `${prefix}${counter}`
}
