import type { FieldDefDTO, WorkflowDefinitionV2DTO } from './v2Model'

export interface WorkflowApiExample { key: 'task' | 'stream' | 'publish'; title: string; code: string }

const scalars = { str: '示例文本', int: 1, float: 0.5, bool: true, json: {}, list: [] }
function placeholder(field: FieldDefDTO): unknown {
  return field.type === 'object'
    ? Object.fromEntries((field.fields ?? []).map(child => [child.key, placeholder(child)]))
    : scalars[field.type]
}
function shellQuote(value: string): string { return "'" + value.replaceAll("'", "'\\''") + "'" }

/** Formal field types only: never insert defaults, credentials or current runtime values. */
export function buildWorkflowApiExamples(definition: WorkflowDefinitionV2DTO): WorkflowApiExample[] {
  const path = '$BASE_URL/api/v1/workflows/' + encodeURIComponent(definition.workflow_id)
  const inputs = Object.fromEntries(definition.inputs.map(field => [field.key, placeholder(field)]))
  function code(endpoint: string, body: unknown, stream = false): string {
    return [
      'curl ' + (stream ? '-N ' : '') + '-X POST "' + path + endpoint + '"',
      '-H "Authorization: Bearer $TOKEN"',
      "-H 'Content-Type: application/json'",
      '-d ' + shellQuote(JSON.stringify(body)),
    ].join(' \\\n  ')
  }
  const publish: WorkflowApiExample = { key: 'publish', title: '发布版本', code: code('/publish', { comment: 'release' }) }
  return definition.kind === 'chat' ? [publish] : [
    { key: 'task', title: '同步执行', code: code('/tasks', inputs) },
    { key: 'stream', title: '流式执行（SSE）', code: code('/tasks/stream', inputs, true) },
    publish,
  ]
}
