/**
 * 从 definition（或后端权威 catalog）推导变量条目、引用类型与拓扑事实的纯函数层。
 *
 * 后端真源：
 * - 条目展开：`app/workflow/catalog.py` `_expand_fields`
 * - 默认输出契约 / effective_outputs：`app/workflow/validation.py` `DEFAULT_NODE_OUTPUTS`
 * - 终端判定：`app/workflow/topology.py:511-513`
 * - loop body 成员：`app/workflow/topology.py` `_body_facts`
 */
import type {
  CatalogEntryDTO, FieldDefDTO, FieldTypeDTO, NodeV2DTO, VariableCatalogDTO, WorkflowDefinitionV2DTO,
} from './v2Model'

const FIELD_TYPES: ReadonlySet<string> = new Set(['str', 'int', 'float', 'bool', 'json', 'list', 'object'])

function field(key: string, type: FieldTypeDTO, fields: FieldDefDTO[] | null = null): FieldDefDTO {
  return { key, type, required: true, default: null, description: '', fields }
}

/** 后端 DEFAULT_NODE_OUTPUTS 的前端镜像；后端注册表是真源，改动需两边同步。 */
export const DEFAULT_OUTPUTS: Record<string, FieldDefDTO[]> = {
  llm: [field('response', 'str'), field('model', 'str'), field('tokens', 'object',
    [field('in', 'int'), field('out', 'int'), field('total', 'int')])],
  http: [field('status_code', 'int'), field('url', 'str'), field('response', 'json')],
  python: [], react: [field('result', 'str'), field('messages', 'list')],
  loop: [field('collected', 'list')], subworkflow: [],
}

/** effective_outputs(node)：node.outputs 非空则用它，否则回落到该类型的默认契约。 */
export function effectiveOutputs(node: Pick<NodeV2DTO, 'type' | 'outputs'>): FieldDefDTO[] {
  return node.outputs.length ? node.outputs : DEFAULT_OUTPUTS[node.type] ?? []
}

/** loop body 成员集合；这些节点不参与外层拓扑（topology.py `outer = nodes - owners.keys()`）。 */
export function loopBodyMembers(definition: WorkflowDefinitionV2DTO): Set<string> {
  const members = new Set<string>()
  for (const node of definition.nodes) {
    if (node.type !== 'loop' || !Array.isArray(node.config.body)) continue
    for (const key of node.config.body) if (typeof key === 'string') members.add(key)
  }
  return members
}

/**
 * 终端节点 = 无外层后继，或有显式 END 边（topology.py:511-513）。多终端合法。
 * V-23 要求每个 definition.outputs 键在恰好一个终端的契约里同名命中。
 */
export function terminalNodes(definition: WorkflowDefinitionV2DTO): NodeV2DTO[] {
  const members = loopBodyMembers(definition)
  const outer = definition.nodes.filter(node => !members.has(node.key))
  const outerKeys = new Set(outer.map(node => node.key))
  const outerEdges = definition.edges.filter(edge => outerKeys.has(edge.source) && (outerKeys.has(edge.target) || edge.target === 'END'))
  const hasSuccessor = new Set(outerEdges.map(edge => edge.source))
  const terminals = new Set(outer.filter(node => !hasSuccessor.has(node.key)).map(node => node.key))
  for (const edge of outerEdges) if (edge.target === 'END') terminals.add(edge.source)
  return outer.filter(node => terminals.has(node.key))
}

function expandFields(fields: FieldDefDTO[], prefix: string[], depth = 1): CatalogEntryDTO[] {
  return fields.flatMap(current => {
    const path = [...prefix, current.key]
    const nested = current.type === 'object' && depth < 3 ? expandFields(current.fields ?? [], path, depth + 1) : []
    return [{ path, type: current.type, description: current.description }, ...nested]
  })
}

/**
 * 变量条目：优先用后端权威 catalog，否则从当前草稿本地推导（尚未预检时的暂定候选）。
 * 两个分支的可见性与类型仍由后端最终校验。
 */
export function catalogEntries(definition: WorkflowDefinitionV2DTO, catalog: VariableCatalogDTO | null): CatalogEntryDTO[] {
  if (catalog) {
    return [...catalog.sys, ...catalog.input, ...catalog.config, ...catalog.state,
      ...Object.values(catalog.nodes).flatMap(node => [...node.outputs, ...node.meta])]
  }
  const sys: CatalogEntryDTO[] = ['trace_id', 'run_id', 'started_at'].map(key => ({ path: ['sys', key], type: 'str', description: '' }))
  if (definition.kind === 'chat') {
    sys.push({ path: ['sys', 'history'], type: 'list', description: '' }, { path: ['sys', 'history_text'], type: 'str', description: '' })
  }
  if (definition.nodes.some(node => node.type === 'loop')) {
    sys.push({ path: ['sys', 'iteration_index'], type: 'int', description: '仅 loop 内' }, { path: ['sys', 'iteration_item'], type: 'json', description: '仅 loop 内' })
  }
  const input: CatalogEntryDTO[] = definition.kind === 'chat'
    ? [{ path: ['input', 'query'], type: 'str', description: '' }]
    : expandFields(definition.inputs, ['input'])
  return [...sys, ...input,
    ...Object.keys(definition.config).map(key => ({ path: ['config', key], type: 'json', description: '' })),
    ...Object.entries(definition.state).map(([key, value]) => ({ path: ['state', key], type: value.type, description: `reducer=${value.reducer}` })),
    ...definition.nodes.flatMap(node => [...expandFields(effectiveOutputs(node), ['nodes', node.key, 'outputs']),
      { path: ['nodes', node.key, 'meta', 'finished_at'], type: 'str', description: '' }])]
}

export interface ResolvedRef {
  type: FieldTypeDTO
  /** 展示用出处标签，如 `llm_1.response`。 */
  source: string
}

function refLabel(path: string[]): string {
  if (path[0] === 'nodes' && path[2] === 'outputs') return [path[1], ...path.slice(3)].filter(Boolean).join('.')
  return path.join('.')
}

/** 按引用路径查类型；未命中契约或类型不在冻结枚举内时返回 null（调用方回落 'str'）。 */
export function resolveRefType(
  path: string[] | null,
  definition: WorkflowDefinitionV2DTO,
  catalog: VariableCatalogDTO | null,
): ResolvedRef | null {
  if (!path || path.length === 0) return null
  const entry = catalogEntries(definition, catalog)
    .find(item => item.path.length === path.length && item.path.every((segment, index) => segment === path[index]))
  if (!entry || !FIELD_TYPES.has(entry.type)) return null
  return { type: entry.type as FieldTypeDTO, source: refLabel(path) }
}
