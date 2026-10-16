import { editableFingerprint, getEditableContent } from './editorDocument'
import type { WorkflowDefinitionV2DTO } from './v2Model'

export interface V2Issue { field: string; message: string; code?: string }
export interface LocatedV2Issue extends V2Issue {
  panel: 'workflow' | 'node' | 'edge'
  nodeKey?: string
  edgeId?: string
  documentToken?: string
}

export function mapV2Issues(issues: V2Issue[], definition: WorkflowDefinitionV2DTO | null): LocatedV2Issue[] {
  return issues.map((raw) => {
    const issue = { ...raw, ...(definition ? { documentToken: issueDocumentToken(definition) } : {}) }
    const path = issue.field.replace(/^\//, '').split('/')
    const index = /^(0|[1-9][0-9]*)$/.test(path[1] ?? '') ? Number(path[1]) : NaN
    if (path[0] === 'nodes' && Number.isSafeInteger(index) && definition?.nodes[index]) {
      return { ...issue, panel: 'node', nodeKey: definition.nodes[index].key }
    }
    if (path[0] === 'edges' && Number.isSafeInteger(index) && definition?.edges[index]) {
      return { ...issue, panel: 'edge', edgeId: `v2-edge-${index}` }
    }
    return { ...issue, panel: 'workflow' }
  })
}

export function issuesFromV2Error(error: unknown, definition: WorkflowDefinitionV2DTO | null): LocatedV2Issue[] {
  const response = (error as { response?: { status?: number; data?: { data?: { metadata?: { issues?: unknown } } } } } | null)?.response
  const issues = response?.status === 422 ? response.data?.data?.metadata?.issues : undefined
  if (Array.isArray(issues)) {
    return mapV2Issues(issues.filter((issue): issue is V2Issue =>
      typeof issue?.field === 'string' && typeof issue?.message === 'string'), definition)
  }
  return mapV2Issues([{ field: 'server', message: '请求失败，请稍后重试' }], definition)
}

function issueDocumentToken(definition: WorkflowDefinitionV2DTO): string {
  return JSON.stringify([definition.workflow_id, definition.kind, editableFingerprint(getEditableContent(definition))])
}
export function isCurrentV2Issue(issue: LocatedV2Issue, definition: WorkflowDefinitionV2DTO): boolean {
  return issue.documentToken !== undefined && issue.documentToken === issueDocumentToken(definition)
}
