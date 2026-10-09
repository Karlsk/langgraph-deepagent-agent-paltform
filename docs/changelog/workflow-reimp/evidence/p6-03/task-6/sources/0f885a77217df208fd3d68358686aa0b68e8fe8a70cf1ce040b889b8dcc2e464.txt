import type { EdgeV2DTO, FieldDefDTO, FieldTypeDTO, NodeV2DTO } from './v2Model'

export type SnippetFieldShapeDTO = Omit<FieldDefDTO, 'default' | 'fields'> & { fields: SnippetFieldShapeDTO[] | null }
export interface SnippetDependencyDTO { path: string[]; type: FieldTypeDTO | null; fields: SnippetFieldShapeDTO[] | null; uses: string[][] }
export interface SnippetBindingDTO { source: string[]; target: string[] }
export interface SnippetLimitsDTO { request_bytes: number; response_bytes: number; nodes: number; graph_nodes: number; graph_edges: number; json_depth: number }
export interface SnippetNoticeDTO { code: string; field: string; message: string }
export interface SnippetVariableDTO { path: string[]; type: FieldTypeDTO | null; fields: SnippetFieldShapeDTO[] | null; scope: 'global' | 'loop_body'; loop_key: string | null }
export interface SnippetOmittedEdgeDTO { source: string; target: string; label: string | null; has_condition: boolean }
export interface SnippetPatchDTO { nodes: NodeV2DTO[]; edges: EdgeV2DTO[]; layout: Record<string, Record<string, unknown>> }
export interface SnippetDocumentDTO extends SnippetPatchDTO {
  format: 'workflow-snippet'; snippet_version: 1; schema_version: '2'
  source: { workflow_id: string; kind: 'task' | 'chat' }
  dependencies: SnippetDependencyDTO[]
}
export interface SnippetExportResponseDTO {
  snippet: SnippetDocumentDTO; selected_node_keys: string[]; expanded_node_keys: string[]
  omitted_edges: SnippetOmittedEdgeDTO[]; warnings: SnippetNoticeDTO[]; limits: SnippetLimitsDTO
}
export interface SnippetPrepareResponseDTO {
  ready_to_apply: boolean; prepared: SnippetPatchDTO | null; key_mapping: Record<string, string>
  requirements: SnippetDependencyDTO[]; variables: SnippetVariableDTO[]; remaining_dependencies: string[][]
  blocking_issues: SnippetNoticeDTO[]; draft_issues: SnippetNoticeDTO[]; warnings: SnippetNoticeDTO[]
  target_hash: string; snippet_hash: string; limits: SnippetLimitsDTO
}

/** Inspect raw tokens before JSON.parse can round numbers or overwrite duplicate keys. */
export function parseSnippetJson(text: string): unknown {
  const containers: (Set<string> | null)[] = []
  for (let index = 0; index < text.length;) {
    const character = text[index]
    if (character === '"') {
      const start = index++
      while (index < text.length && text[index] !== '"') {
        if (text[index] === '\\') index++
        index++
      }
      const token = text.slice(start, ++index)
      const value = JSON.parse(token) as string
      // JSON allows escaped surrogates; the wire contract requires valid Unicode.
      for (let offset = 0; offset < value.length; offset++) {
        const code = value.charCodeAt(offset)
        if (code >= 0xd800 && code <= 0xdbff) {
          const next = value.charCodeAt(++offset)
          if (!(next >= 0xdc00 && next <= 0xdfff)) throw new Error('片段 JSON 包含非法 Unicode，请修正原文。')
        } else if (code >= 0xdc00 && code <= 0xdfff) throw new Error('片段 JSON 包含非法 Unicode，请修正原文。')
      }
      let following = index
      while (/\s/.test(text[following] ?? '') && following < text.length) following++
      if (text[following] === ':') {
        const keys = containers.at(-1)
        if (keys?.has(value)) throw new Error('片段 JSON 包含重复键，请修正原文。')
        keys?.add(value)
      }
    } else if (character === '{' || character === '[') {
      containers.push(character === '{' ? new Set() : null); index++
    } else if (character === '}' || character === ']') {
      containers.pop(); index++
    } else if (character === '-' || /\d/.test(character)) {
      const token = text.slice(index).match(/^-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/)?.[0]
      if (!token) throw new Error('片段 JSON 格式无效，请修正原文。')
      const value = Number(token)
      if (!Number.isFinite(value) || Number.isInteger(value) && !Number.isSafeInteger(value)) {
        throw new Error('浏览器不支持此片段中的超大整数或非有限数；已拒绝导入以避免数值丢失，请使用可精确表示的数值。')
      }
      index += token.length
    } else index++
  }
  return JSON.parse(text) as unknown
}
