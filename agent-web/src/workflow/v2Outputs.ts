/** Chat answer helpers; formal task results use taskOutputs. */
import type { NodeV2DTO, WorkflowDefinitionV2DTO } from './v2Model'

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
