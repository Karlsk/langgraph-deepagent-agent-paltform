/**
 * 展示名翻译层：节点 key 是系统生成的 uuid（不可变、不可读），
 * 所有 UI 文案一律显示 node.name；本模块只影响展示，不改变任何存储的 DSL 值。
 */
import type { WorkflowDefinitionV2DTO } from './v2Model'

/** 节点展示名：优先 node.name，回落 key。 */
export function nodeLabelOf(definition: WorkflowDefinitionV2DTO | null | undefined, key: string): string {
  const node = definition?.nodes.find(item => item.key === key)
  const label = node?.name || key
  if (!node || !definition || definition.nodes.filter(item => (item.name || item.key) === label).length < 2) return label
  let length = Math.min(8, key.length)
  while (length < key.length && definition.nodes.some(item => item.key !== key && item.key.startsWith(key.slice(0, length)))) length = Math.min(length + 4, key.length)
  return `${label} · ${node.type} · ${key.slice(0, length)}`
}

/** 引用路径的展示标签：nodes.<key>.outputs.<f> → 「<name>.<f>」，其余原样点连。 */
export function refLabelOf(definition: WorkflowDefinitionV2DTO | null | undefined, path: string[]): string {
  if (path[0] === 'nodes' && path[2] === 'outputs') {
    return [nodeLabelOf(definition, path[1]), ...path.slice(3)].filter(Boolean).join('.')
  }
  return path.join('.')
}
