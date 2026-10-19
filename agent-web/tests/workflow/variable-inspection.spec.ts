import { describe, expect, it } from 'vitest'
import { declarationRows, inspectAuditValue, type InspectionTarget, type InspectionSelection } from '@/workflow/variableInspection'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow, type VariableCatalogDTO } from '@/workflow/v2Model'
import type { WorkflowRunDetail } from '@/api/workflow'

const target: InspectionTarget = { workflowId: 'rich', rootRunId: 'root', runId: 'root', instance: null }
const selection = (path: string[], side: 'inputs' | 'outputs' = 'outputs', owner = target): InspectionSelection => ({ target: owner, side, path })
function detail(): WorkflowRunDetail {
  return { id: 1, workflow_id: 'rich', run_id: 'root', root_run_id: 'root', workflow_version: 7,
    status: 'success', duration_ms: 1, node_count: 2, error_message: null, created_by: null, created_at: '2026-10-19',
    input_data: { query: 'audit input' }, output_data: { zero: 0, flag: false, nil: null, text: '', list: [], object: {}, masked: '***REDACTED***', long: 'kept...(truncated)' },
    output_json: '{}', execution_logs: [], definition_snapshot: 'DO_NOT_READ', nodes: [
      { id: 11, run_id: 'root', node_key: 'same', node_type: 'python', status: 'success', iteration_index: 0, attempt: 1, sub_run_id: null, inputs: { item: 'one' }, outputs: { value: 'first' } },
      { id: 12, run_id: 'root', node_key: 'same', node_type: 'python', status: 'success', iteration_index: 1, attempt: 2, sub_run_id: null, inputs: { item: 'two' }, outputs: { value: 'second' }, meta: { omitted: true, skipped: true } },
    ] }
}
describe('read-only declaration projection', () => {
  it('never exposes config values, state defaults or secret references', () => {
    const doc = cloneWorkflow(richWorkflow)
    doc.config = { private_config: 'CONFIG_SECRET' }
    doc.state = { count: { type: 'int', reducer: 'add', default: 'STATE_SECRET' } }
    doc.secrets = { hidden: { env: 'ENV_SECRET' } }
    const rows = declarationRows(doc, null, null)
    expect(rows.some(row => row.path.join('/') === 'config/private_config')).toBe(true)
    expect(rows.find(row => row.path.join('/') === 'state/count')?.type).toBe('int')
    expect(JSON.stringify(rows)).not.toMatch(/CONFIG_SECRET|STATE_SECRET|ENV_SECRET|"namespace":"secrets"/)
    expect(rows.every(row => !('value' in row))).toBe(true)
  })
  it('retains authoritative paths and loop scope metadata without claiming execution availability', () => {
    const catalog: VariableCatalogDTO = { sys: [], input: [], config: [], state: [], nodes: {} }
    catalog.nodes.fetch = { key: 'fetch', kind: 'http', outputs: [{ path: ['nodes', 'fetch', 'outputs', 'body'], type: 'json', description: 'recorded declaration' }], meta: [], scope: 'loop_body', loop_key: 'loop' }
    const rows = declarationRows(richWorkflow, catalog, null)
    expect(rows.find(row => row.path.join('/') === 'nodes/fetch/outputs/body')).toMatchObject({ namespace: 'nodes', type: 'json', description: 'recorded declaration', scopeHint: expect.stringContaining('loop') })
    expect(rows.every(row => !('available' in row))).toBe(true)
  })
})
describe('authorized audit value projection', () => {
  it.each(['zero', 'flag', 'nil', 'text', 'list', 'object', 'masked', 'long'])('preserves recorded %s exactly', key => {
    const run = detail()
    expect(inspectAuditValue(run, target, selection([key]))).toEqual({ state: 'recorded', value: run.output_data[key], canCopy: true })
  })
  it('uses only selected side and own-property segments including dots, empty keys and prototype names', () => {
    const run = detail()
    run.output_data = JSON.parse('{"a.b":{"":{"__proto__":{"value":false}}},"list":[0,null]}')
    expect(inspectAuditValue(run, target, selection(['a.b', '', '__proto__', 'value']))).toMatchObject({ state: 'recorded', value: false })
    expect(inspectAuditValue(run, target, selection(['list', '1']))).toMatchObject({ state: 'recorded', value: null })
    expect(inspectAuditValue(run, target, selection(['constructor']))).toEqual({ state: 'unrecorded', canCopy: false })
    expect(inspectAuditValue(run, target, selection(['query'], 'inputs'))).toMatchObject({ value: 'audit input' })
    expect(inspectAuditValue(run, target, selection(['query']))).toMatchObject({ state: 'unrecorded' })
  })
  it('does not infer omitted, skipped, state or secret values from empty data or meta', () => {
    const run = detail()
    const nodeTarget: InspectionTarget = { ...target, instance: { runId: 'root', kind: 'audit', id: '12' } }
    for (const key of ['missing', 'sys', 'state', 'config', 'secrets']) expect(inspectAuditValue(run, nodeTarget, selection([key], 'outputs', nodeTarget))).toEqual({ state: 'unrecorded', canCopy: false })
    expect(inspectAuditValue(run, nodeTarget, selection([], 'outputs', nodeTarget))).toMatchObject({ state: 'recorded', value: { value: 'second' } })
  })
  it('keeps iterations and attempts isolated and invalidates a selected field when identity or data changes', () => {
    const run = detail()
    const first: InspectionTarget = { ...target, instance: { runId: 'root', kind: 'audit', id: '11' } }
    const second: InspectionTarget = { ...target, instance: { runId: 'root', kind: 'audit', id: '12' } }
    expect(inspectAuditValue(run, first, selection(['value'], 'outputs', first))).toMatchObject({ value: 'first' })
    expect(inspectAuditValue(run, second, selection(['value'], 'outputs', second))).toMatchObject({ value: 'second' })
    expect(inspectAuditValue(run, second, selection(['value'], 'outputs', first))).toEqual({ state: 'unavailable', canCopy: false })
    delete run.nodes![1]!.outputs!.value
    expect(inspectAuditValue(run, second, selection(['value'], 'outputs', second))).toMatchObject({ state: 'unrecorded' })
  })
  it('rejects missing, foreign, stale-root and unassociated live instances without falling back to root', () => {
    const run = detail()
    for (const owner of [
      { ...target, workflowId: 'child' }, { ...target, runId: 'child' }, { ...target, rootRunId: 'new-root' },
      { ...target, instance: { runId: 'root', kind: 'execution' as const, id: '11' } },
      { ...target, instance: { runId: 'root', kind: 'audit' as const, id: '99' } },
      { ...target, instance: { runId: 'child', kind: 'audit' as const, id: '11' } },
    ]) expect(inspectAuditValue(run, owner, selection([], 'outputs', owner))).toEqual({ state: 'unavailable', canCopy: false })
    expect(inspectAuditValue(null, target, selection([]))).toEqual({ state: 'unavailable', canCopy: false })
  })
  it('uses child audit data independently from root and never normalizes recorded values through current types', () => {
    const run = { ...detail(), run_id: 'child', workflow_id: 'child-workflow', workflow_version: 42, output_data: { zero: 'not an integer' } }
    const child: InspectionTarget = { ...target, runId: 'child', workflowId: 'child-workflow' }
    expect(inspectAuditValue(run, child, selection(['zero'], 'outputs', child))).toMatchObject({ value: 'not an integer' })
  })
})
