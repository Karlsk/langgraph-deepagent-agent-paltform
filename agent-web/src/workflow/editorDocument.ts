/** The editable document owns all persisted content; server metadata never travels in history. */
import { cloneV2Value, type WorkflowDefinitionV2DTO } from './v2Model'

export type EditorDocumentMeta = Pick<WorkflowDefinitionV2DTO, 'workflow_id' | 'kind' | 'version' | 'status'>
export type EditableWorkflowContent = Omit<WorkflowDefinitionV2DTO, keyof EditorDocumentMeta>

export function getEditableContent(definition: WorkflowDefinitionV2DTO): EditableWorkflowContent {
  const { workflow_id: _id, kind: _kind, version: _version, status: _status, ...content } = definition
  return cloneV2Value(content)
}
export function assembleEditorDocument(meta: EditorDocumentMeta, content: EditableWorkflowContent): WorkflowDefinitionV2DTO {
  return cloneV2Value({ ...content, workflow_id: meta.workflow_id, kind: meta.kind, version: meta.version, status: meta.status })
}
function canonical(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(canonical)
  if (value !== null && typeof value === 'object') return Object.fromEntries(Object.entries(value).sort(([a], [b]) => a.localeCompare(b)).map(([key, item]) => [key, canonical(item)]))
  return value
}
export function editableFingerprint(content: EditableWorkflowContent): string { return JSON.stringify(canonical(content)) }

/** Syntax/identity only: missing reference targets are repairable semantic drafts. */
export function documentStructureIssue(definition: WorkflowDefinitionV2DTO, checkEndpoints = true): { field: string; message: string } | null {
  const keys = new Set<string>()
  for (const [i, node] of definition.nodes.entries()) {
    if (!/^(?:[a-z][a-z0-9_]*|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/.test(node.key) || node.key === 'END' || node.key.length > 128 || node.key === '__io_input__' || node.key.startsWith('__note_')) return { field: `nodes/${i}/key`, message: '节点 key 格式无效或与画布保留标识冲突' }
    if (keys.has(node.key)) return { field: `nodes/${i}/key`, message: '节点 key 重复' }
    keys.add(node.key)
  }
  for (const [i, edge] of definition.edges.entries()) {
    if (checkEndpoints && (!keys.has(edge.source) || (edge.target !== 'END' && !keys.has(edge.target)))) return { field: `edges/${i}`, message: '边的端点不存在' }
  }
  function visit(value: unknown, path: string): { field: string; message: string } | null {
    if (Array.isArray(value)) {
      for (const [i, item] of value.entries()) { const issue = visit(item, `${path}/${i}`); if (issue) return issue }
    } else if (value !== null && typeof value === 'object') {
      const object = value as Record<string, unknown>
      if (Object.keys(object).length === 1 && Object.hasOwn(object, 'ref')) {
        if (!Array.isArray(object.ref) || object.ref.length === 0 || !object.ref.every(part => typeof part === 'string')) return { field: path, message: 'ref 必须为非空字符串路径数组' }
        return null
      }
      for (const [key, item] of Object.entries(object)) { const issue = visit(item, `${path}/${key}`); if (issue) return issue }
    }
    return null
  }
  // Ref syntax is interpreted only in the DSL binding slots, not opaque layout/config metadata.
  for (const [i, node] of definition.nodes.entries()) {
    const inputIssue = visit(node.inputs, `nodes/${i}/inputs`); if (inputIssue) return inputIssue
    const configKeys = node.type === 'loop' ? ['items', 'exit_when', 'while'] : node.type === 'subworkflow' ? ['inputs_mapping'] : []
    for (const key of configKeys) { const issue = visit(node.config[key], `nodes/${i}/config/${key}`); if (issue) return issue }
  }
  for (const [i, edge] of definition.edges.entries()) { const issue = visit(edge.condition, `edges/${i}/condition`); if (issue) return issue }
  return null
}
