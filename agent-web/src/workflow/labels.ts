/**
 * 展示名翻译层：节点 key 是系统生成的 uuid（不可变、不可读），
 * 所有 UI 文案一律显示 node.name；本模块只影响展示，不改变任何存储的 DSL 值。
 */
import type { WorkflowDefinitionV2DTO } from './v2Model'

/** 节点展示名：优先 node.name，回落 key。 */
export function nodeLabelOf(definition: WorkflowDefinitionV2DTO | null | undefined, key: string): string {
  const node = definition?.nodes.find(item => item.key === key)
  return node?.name || key
}

/** 引用路径的展示标签：nodes.<key>.outputs.<f> → 「<name>.<f>」，其余原样点连。 */
export function refLabelOf(definition: WorkflowDefinitionV2DTO | null | undefined, path: string[]): string {
  if (path[0] === 'nodes' && path[2] === 'outputs') {
    return [nodeLabelOf(definition, path[1]), ...path.slice(3)].filter(Boolean).join('.')
  }
  return path.join('.')
}
