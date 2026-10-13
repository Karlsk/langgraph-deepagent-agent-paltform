/**
 * task 输出字段推导、并集重算与 chat 固定出口的纯函数层。
 *
 * 后端真源：
 * - V-23 唯一投影：`app/workflow/validation.py:1029-1049`
 * - 运行期按同名键投影（没有重命名/取值映射）：`app/workflow/graph_builder.py:513-524`
 * - 输出类型运行期强校验：`app/workflow/outputs_contract.py:90-93`
 * - chat 流式条件：`app/workflow/answer_stream.py:24-60`
 * - chat 保存期 answer 出口检查：`app/workflow/validation.py:618-647`
 */
import { effectiveOutputs, resolveRefType, terminalNodes } from './v2Catalog'
import { nodeLabelOf } from './labels'
import type { NodeDescriptorCollectionDTO } from './nodeDescriptors'
import type { CanvasOutputNode } from './v2IoNodes'
import type {
  FieldDefDTO, FieldTypeDTO, NodeV2DTO, OutputFieldDraftDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO,
} from './v2Model'

export type OutputIssueCode =
  | 'EMPTY_KEY' | 'NO_REF' | 'NOT_NODE_REF' | 'NOT_TERMINAL' | 'SUB_PATH' | 'KEY_MISMATCH' | 'UNRESOLVED' | 'DUPLICATE_TYPE'

export interface OutputIssue {
  code: OutputIssueCode
  /** error 阻断草稿保存；warning 只提示（V-23 由后端在保存/预检时给最终结论）。 */
  level: 'error' | 'warning'
  hint: string
}

export interface OutputFieldVerdict {
  /** 推导类型；未命中契约时回落 'str'。 */
  type: FieldTypeDTO
  /** 展示用出处，如 `LLM 1.response`（节点部分是展示名）；未命中为 null。 */
  source: string | null
  /** 引用指向的终端契约顶层键（子路径取其顶层键，便于「一键填充」）；非节点引用为 null。 */
  refKey: string | null
  issues: OutputIssue[]
}

/**
 * 单个输出字段草稿的行内判定。type 永远由 ref 推导，绝不落库，避免与节点契约漂移。
 * `conflicts` 是 conflictingKeys() 的结果：同名字段在多个输出节点上推导出不同类型。
 */
export function inspectOutputField(
  field: OutputFieldDraftDTO,
  definition: WorkflowDefinitionV2DTO,
  catalog: VariableCatalogDTO | null,
  conflicts: ReadonlySet<string> = new Set(),
  descriptors: NodeDescriptorCollectionDTO | null = null,
): OutputFieldVerdict {
  const issues: OutputIssue[] = []
  const resolved = resolveRefType(field.ref, definition, catalog, descriptors)
  const key = field.key.trim()
  let refKey: string | null = null
  // 空白行只是编辑中间态：unionOutputs 会跳过空 key，降级为 warning 避免锁死保存。
  if (!key) issues.push({ code: 'EMPTY_KEY', level: 'warning', hint: '字段名称不能为空；空白行不会被采纳进 outputs。' })
  if (!field.ref || field.ref.length === 0) {
    issues.push({ code: 'NO_REF', level: 'warning', hint: '尚未选择引用；运行期投影只取终端节点 outputs 的同名键，该字段不会被填充。' })
  } else if (field.ref[0] !== 'nodes' || field.ref[2] !== 'outputs') {
    issues.push({ code: 'NOT_NODE_REF', level: 'warning', hint: '引用必须指向某个节点的 outputs；投影只按同名键拷贝终端节点的输出（graph_builder.py:513-524）。' })
  } else {
    const terminals = new Set(terminalNodes(definition).map(node => node.key))
    const nodeKey = field.ref[1]
    if (!terminals.has(nodeKey)) {
      issues.push({ code: 'NOT_TERMINAL', level: 'warning', hint: `${nodeLabelOf(definition, nodeKey)} 不是终端节点；输出键必须由终端节点提供，否则保存报 OUTPUT_KEY_UNPROJECTED（V-23）。` })
    }
    refKey = typeof field.ref[3] === 'string' ? field.ref[3] : null
    if (key && refKey !== null && refKey !== key) {
      issues.push({ code: 'KEY_MISMATCH', level: 'warning', hint: `重命名不会被采纳：运行期按同名键投影，保存会得到 OUTPUT_KEY_UNPROJECTED（应为 ${refKey}）。` })
    }
    if (field.ref.length !== 4) {
      issues.push({ code: 'SUB_PATH', level: 'warning', hint: `只支持终端契约的顶层键${refKey ? `（该引用应写 ${refKey}）` : ''}；子路径不会被投影。` })
    }
  }
  if (field.ref && field.ref.length > 0 && resolved === null) {
    issues.push({ code: 'UNRESOLVED', level: 'warning', hint: '未命中输出契约，类型按 str 处理；运行期若拿到别的类型会报 ContractMismatchError。' })
  }
  if (conflicts.has(key)) {
    issues.push({ code: 'DUPLICATE_TYPE', level: 'error', hint: '同名字段在多个输出节点上推导出不同类型；并集只保留首次出现的那个，请统一引用。' })
  }
  return { type: resolved?.type ?? 'str', source: resolved?.source ?? null, refKey, issues }
}

/** 同名 key 在多个输出节点上推导出不同类型的冲突键（同名同类型不算冲突，去重即可）。 */
export function conflictingKeys(
  nodes: CanvasOutputNode[],
  definition: WorkflowDefinitionV2DTO,
  catalog: VariableCatalogDTO | null,
  descriptors: NodeDescriptorCollectionDTO | null = null,
): Set<string> {
  const typesByKey = new Map<string, Set<FieldTypeDTO>>()
  for (const node of nodes) {
    for (const field of node.fields) {
      const key = field.key.trim()
      if (!key) continue
      const type = resolveRefType(field.ref, definition, catalog, descriptors)?.type ?? 'str'
      typesByKey.set(key, new Set([...(typesByKey.get(key) ?? []), type]))
    }
  }
  return new Set([...typesByKey].filter(([, types]) => types.size > 1).map(([key]) => key))
}

/**
 * 并集重算：唯一写 definition.outputs 的路径（仅 task）。
 *
 * - `type` 由引用推导，推导不到回落旧条目的类型，再回落 'str'；
 * - `required` / `default` 一律从旧条目保留（UI 不提供编辑）：降级 required 会改变发布门结论
 *   （validation.py:508-539 只校验 required 输出），chat 下还会触发 ANSWER_OUTLET_INVALID；
 * - 没有任何输出节点认领的旧键原样保留，交给「未归属」区显式分配或删除，绝不静默丢弃。
 */
export function unionOutputs(
  definition: WorkflowDefinitionV2DTO,
  nodes: CanvasOutputNode[],
  catalog: VariableCatalogDTO | null,
  descriptors: NodeDescriptorCollectionDTO | null = null,
): FieldDefDTO[] {
  const previous = new Map(definition.outputs.map(field => [field.key, field]))
  const union = new Map<string, FieldDefDTO>()
  const claimed = new Set<string>()
  for (const node of nodes) {
    for (const field of node.fields) {
      const key = field.key.trim()
      if (!key) continue
      claimed.add(key)
      if (union.has(key)) continue
      const before = previous.get(key)
      const type = resolveRefType(field.ref, definition, catalog, descriptors)?.type ?? before?.type ?? 'str'
      const entry: FieldDefDTO = {
        key, type, required: before?.required ?? false, default: before?.default ?? null, description: field.description,
      }
      if (type === 'object') entry.fields = before?.fields ?? null
      union.set(key, entry)
    }
  }
  for (const field of definition.outputs) if (!claimed.has(field.key)) union.set(field.key, field)
  return [...union.values()]
}

export interface UnclaimedOutput {
  field: FieldDefDTO
  /** 契约里同名命中的终端；V-23 要求恰好一个，0 个或多个都会在保存时报 OUTPUT_KEY_UNPROJECTED。 */
  providers: string[]
}

/** definition.outputs 里没有任何输出节点认领的键（只读列出，提供「分配」与「删除」两个动作）。 */
export function unclaimedOutputs(definition: WorkflowDefinitionV2DTO, nodes: CanvasOutputNode[], descriptors: NodeDescriptorCollectionDTO | null = null): UnclaimedOutput[] {
  const claimed = new Set(nodes.flatMap(node => node.fields.map(field => field.key.trim())).filter(Boolean))
  const terminals = terminalNodes(definition)
  return definition.outputs
    .filter(field => !claimed.has(field.key))
    .map(field => ({
      field,
      providers: terminals
        .filter(terminal => effectiveOutputs(terminal, descriptors).some(candidate => candidate.key === field.key))
        .map(terminal => terminal.key),
    }))
}

/** chat 的回答来源：打了 is_answer 标记的节点（后端只接受 llm/react，validation.py:618-647）。 */
export function chatAnswerProviders(definition: WorkflowDefinitionV2DTO): NodeV2DTO[] {
  return definition.nodes.filter(node => node.is_answer)
}

/**
 * answer_stream.py:28-60 的廉价镜像：只列「结构上一定不可证」的障碍，不做可达性证明。
 * 结论仅作提示，后端 answer_stream_source 才是真源。
 */
export function chatStreamingBlockers(definition: WorkflowDefinitionV2DTO): string[] {
  const blockers: string[] = []
  const types = new Set(definition.nodes.map(node => node.type))
  for (const type of ['loop', 'subworkflow', 'react']) if (types.has(type)) blockers.push(`存在 ${type} 节点`)
  if (definition.edges.some(edge => edge.condition !== null)) blockers.push('存在条件边')
  const providers = chatAnswerProviders(definition)
  if (providers.length !== 1) blockers.push(`is_answer 节点数为 ${providers.length}（流式需恰好 1 个）`)
  else if (providers[0].type !== 'llm') blockers.push(`is_answer 标在 ${providers[0].type} 节点上（流式仅支持 llm）`)
  return blockers
}
