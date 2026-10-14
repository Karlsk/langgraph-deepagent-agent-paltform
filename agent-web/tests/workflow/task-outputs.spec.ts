import { describe, expect, it } from 'vitest'
import { createBlankWorkflow, type FieldDefDTO, type NodeV2DTO } from '@/workflow/v2Model'
import { setOutputBinding, removeOutputBinding, mergeTaskOutputFields, canConnectTaskNodes, inferOutputBinding } from '@/workflow/taskOutputs'
import { planNodeDeletion } from '@/workflow/v2Deletion'

const field = (key: string, type: FieldDefDTO['type'] = 'str', description = ''): FieldDefDTO => ({ key, type, required: true, default: null, description })
const out = (): NodeV2DTO => ({ key: 'out', type: 'output', name: '结果', config: {}, inputs: {}, outputs: [], is_answer: false })
describe('正式任务输出绑定', () => {
  it('绑定支持重命名和已声明 object 子字段，保留原对象', () => {
    const d = createBlankWorkflow('task', 'task')
    d.nodes = [{ ...out(), key: 'llm', type: 'llm', outputs: [{ key: 'result', type: 'object', required: true, description: '', fields: [{ key: 'title', type: 'str', required: true, description: '标题' }] }] }, out()]
    const before = JSON.stringify(d)
    d.nodes[1] = setOutputBinding(d.nodes[1], field('summary', 'str', '标题'), { ref: ['nodes', 'llm', 'outputs', 'result', 'title'] })
    expect(d.nodes[1].inputs.summary).toEqual({ ref: ['nodes', 'llm', 'outputs', 'result', 'title'] })
    expect(d.nodes[1].outputs).toEqual([field('summary', 'str', '标题')])
    const fields = mergeTaskOutputFields(d)
    expect(fields).toEqual([{ key: 'summary', type: 'str', required: true, default: null, description: '标题' }])
    expect(JSON.parse(before).nodes[1].inputs).toEqual({})
    expect(d.outputs).toEqual([])
  })
  it('无法推导不回填 str；保持流声明 required/default/说明', () => {
    const d = createBlankWorkflow('task', 'task')
    d.outputs = [{ key: 'count', type: 'int', required: false, default: 4, description: '可选' }]
    d.nodes = [{ ...setOutputBinding(out(), field('count', 'int'), 0), inputs: { count: 0, unknown: null } }]
    expect(mergeTaskOutputFields(d)).toEqual(d.outputs)
    expect(d.nodes[0].outputs).toEqual([field('count', 'int')])
  })
  it('删除绑定只删除本节点声明，流契约与下游引用留给用户处理', () => {
    const d = createBlankWorkflow('task', 'task')
    d.nodes = [setOutputBinding(out(), field('summary'), 'literal')]
    d.outputs = mergeTaskOutputFields(d)
    d.nodes[0] = removeOutputBinding(d.nodes[0], 'summary')
    expect(d.nodes[0].inputs).toEqual({})
    expect(d.nodes[0].outputs).toEqual([])
    expect(mergeTaskOutputFields(d)[0].key).toBe('summary')
  })
  it('真实节点删除保留结果声明和失效 ref，并报告路径', () => {
    const d = createBlankWorkflow('task', 'task')
    d.nodes = [out(), { ...out(), key: 'consumer', inputs: { summary: { ref: ['nodes', 'out', 'outputs', 'summary'] } } }]
    d.edges = [{ source: 'out', target: 'END', condition: null, label: null }]
    d.outputs = [{ key: 'summary', type: 'str', required: true, description: '' }]
    const plan = planNodeDeletion(d, ['out'], 'keep-members')
    expect(plan.nextDefinition.outputs).toEqual(d.outputs)
    expect(plan.affectedPaths).toContain('nodes/0/inputs/summary')
  })
  it('output仅接END，Loop body/chat不能接入正式输出', () => {
    const d = createBlankWorkflow('task', 'task')
    d.nodes = [out(), { ...out(), key: 'source', type: 'python' }]
    expect(canConnectTaskNodes(d, 'out', 'source').ok).toBe(false)
    expect(canConnectTaskNodes(d, 'source', 'out').ok).toBe(true)
    expect(canConnectTaskNodes(d, 'out', 'END').ok).toBe(true)
    d.nodes.push({ ...out(), key: 'loop', type: 'loop', config: { body: ['source'] } })
    expect(canConnectTaskNodes(d, 'source', 'out').ok).toBe(false)
    d.kind = 'chat'
    expect(canConnectTaskNodes(d, 'source', 'out').ok).toBe(false)
  })
})
it.each([
  ['${input.name}', 'str'], [false, 'bool'], [0, 'int'], [1.5, 'float'], [[0, false], 'list'], [{ count: 0, detail: { valid: false } }, 'object'], [null, null],
] as const)('来源原类型 %j 保持 %s，不猜测未知值', (value, type) => {
  const d = createBlankWorkflow('task', 'task')
  const result = inferOutputBinding(d, 'value', value)
  expect(result?.type ?? null).toBe(type)
  if (result?.type === 'object') expect(result.fields?.[1].fields?.[0].type).toBe('bool')
})
it('引用来自当前输入/state/节点完整object；json子路径与list索引不能猜类型', () => {
  const d = createBlankWorkflow('task', 'task')
  d.inputs = [field('name'), field('opaque', 'json'), field('items', 'list')]
  d.state.count = { type: 'int', default: 0, reducer: 'last' }
  d.nodes = [{ ...out(), key: 'source', type: 'python', outputs: [field('count', 'int')] }]
  const infer = (ref: string[]) => inferOutputBinding(d, 'value', { ref })
  expect(infer(['input', 'name'])?.type).toBe('str')
  expect(infer(['state', 'count'])?.type).toBe('int')
  expect(infer(['nodes', 'source', 'outputs'])?.fields).toEqual(d.nodes[0].outputs)
  expect(infer(['input', 'opaque', 'child'])).toBeNull()
  expect(infer(['input', 'items', '0'])).toBeNull()
  expect(infer(['nodes', 'missing', 'outputs', 'count'])).toBeNull()
})
it('正式结果可绑定已知sys和node meta；未知根保持无法推导', () => {
  const d = createBlankWorkflow('task', 'task')
  expect(inferOutputBinding(d, 'run', { ref: ['sys', 'run_id'] })?.type).toBe('str')
  expect(inferOutputBinding(d, 'item', { ref: ['sys', 'iteration_item'] })?.type).toBe('json')
  expect(inferOutputBinding(d, 'finished', { ref: ['nodes', 'source', 'meta', 'finished_at'] })?.type).toBe('str')
  expect(inferOutputBinding(d, 'unknown', { ref: ['config', 'unknown'] })).toBeNull()
})
