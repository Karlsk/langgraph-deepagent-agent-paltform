/**
 * v2Catalog 纯函数测试：默认输出契约镜像、effective_outputs、loop body 成员、
 * 终端判定（镜像 topology.py:511-513）、变量条目推导与引用类型解析。
 */
import { descriptors, DEFAULT_OUTPUTS } from '../fixtures/node-descriptors'
import { describe, expect, it } from 'vitest'

import {
  catalogEntries as catalogEntriesRaw, effectiveOutputs as effectiveOutputsRaw, loopBodyMembers, resolveRefType as resolveRefTypeRaw, terminalNodes,
} from '@/workflow/v2Catalog'
import { cloneWorkflow, type VariableCatalogDTO, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'

function definition(overrides: Partial<WorkflowDefinitionV2DTO> = {}): WorkflowDefinitionV2DTO {
  return { ...cloneWorkflow(richWorkflow), ...overrides }
}

describe('DEFAULT_OUTPUTS / effectiveOutputs', () => {
  it('镜像后端 DEFAULT_NODE_OUTPUTS 的六种注册类型', () => {
    expect(DEFAULT_OUTPUTS.llm.map(field => field.key)).toEqual(['response', 'model', 'tokens'])
    expect(DEFAULT_OUTPUTS.http.map(field => field.type)).toEqual(['int', 'str', 'json'])
    expect(DEFAULT_OUTPUTS.react.map(field => field.key)).toEqual(['result', 'messages'])
    expect(DEFAULT_OUTPUTS.loop.map(field => field.key)).toEqual(['collected'])
    expect(DEFAULT_OUTPUTS.python).toEqual([])
    expect(DEFAULT_OUTPUTS.subworkflow).toEqual([])
  })

  it('node.outputs 非空则优先，否则回落类型默认契约', () => {
    const fetch = richWorkflow.nodes[0]
    expect(effectiveOutputs(fetch).map(field => field.key)).toEqual(['answer'])
    const loop = richWorkflow.nodes[1]
    expect(loop.outputs).toEqual([])
    expect(effectiveOutputs(loop).map(field => field.key)).toEqual(['collected'])
  })

  it('未注册类型无默认契约时返回空数组', () => {
    expect(effectiveOutputs({ type: 'future_plugin', outputs: [] })).toEqual([])
  })
})

describe('loopBodyMembers / terminalNodes', () => {
  it('loop body 成员被排除在外层拓扑之外', () => {
    expect([...loopBodyMembers(richWorkflow)]).toEqual(['body_a'])
  })

  it('显式 END 边的 source 是终端，body 成员不算终端', () => {
    expect(terminalNodes(richWorkflow).map(node => node.key)).toEqual(['loop_a'])
  })

  it('无外层后继的节点也是终端（多终端合法）', () => {
    const next = definition({
      nodes: [
        { key: 'a', type: 'llm', name: 'a', inputs: {}, config: {}, outputs: [], is_answer: false },
        { key: 'b', type: 'http', name: 'b', inputs: {}, config: {}, outputs: [], is_answer: false },
      ],
      edges: [],
      entry_point: 'a',
    })
    expect(terminalNodes(next).map(node => node.key)).toEqual(['a', 'b'])
  })

  it('body 成员即使没有出边也不进终端集合', () => {
    const next = definition({
      nodes: [
        { key: 'loop_a', type: 'loop', name: 'L', inputs: {}, config: { body: ['body_a'] }, outputs: [], is_answer: false },
        { key: 'body_a', type: 'llm', name: 'B', inputs: {}, config: {}, outputs: [], is_answer: false },
      ],
      edges: [{ source: 'loop_a', target: 'END', condition: null, label: null }],
      entry_point: 'loop_a',
    })
    expect(terminalNodes(next).map(node => node.key)).toEqual(['loop_a'])
  })
})

describe('catalogEntries', () => {
  it('无权威 catalog 时从草稿本地推导 sys/input/config/state/nodes 条目', () => {
    const paths = catalogEntries(richWorkflow, null).map(entry => entry.path.join('.'))
    expect(paths).toContain('sys.trace_id')
    expect(paths).toContain('sys.iteration_index')
    expect(paths).toContain('input.query')
    expect(paths).toContain('input.query.text')
    expect(paths).toContain('config.region')
    expect(paths).toContain('state.rows')
    expect(paths).toContain('nodes.fetch.outputs.answer')
    expect(paths).toContain('nodes.loop_a.outputs.collected')
    expect(paths).toContain('nodes.body_a.outputs.tokens.total')
    expect(paths).toContain('nodes.body_a.meta.finished_at')
  })

  it('task 不注入 chat 专属的 sys.history / input.query 快捷条目', () => {
    const paths = catalogEntries(richWorkflow, null).map(entry => entry.path.join('.'))
    expect(paths).not.toContain('sys.history')
    expect(paths).not.toContain('sys.history_text')
  })

  it('chat 注入 history 与 input.query，且不展开 inputs', () => {
    const chat = definition({ kind: 'chat', inputs: [], nodes: richWorkflow.nodes.slice(0, 1), edges: [] })
    const paths = catalogEntries(chat, null).map(entry => entry.path.join('.'))
    expect(paths).toContain('sys.history')
    expect(paths).toContain('sys.history_text')
    expect(paths).toContain('input.query')
    expect(paths).not.toContain('sys.iteration_index')
  })

  it('有权威 catalog 时原样采用服务端条目，不做本地推导', () => {
    const catalog: VariableCatalogDTO = {
      sys: [{ path: ['sys', 'run_id'], type: 'str', description: '' }],
      input: [], config: [], state: [],
      nodes: { only: { key: 'only', kind: 'llm', outputs: [{ path: ['nodes', 'only', 'outputs', 'response'], type: 'str', description: '' }], meta: [], scope: 'global', loop_key: null } },
    }
    expect(catalogEntries(richWorkflow, catalog)).toEqual([
      { path: ['sys', 'run_id'], type: 'str', description: '' },
      { path: ['nodes', 'only', 'outputs', 'response'], type: 'str', description: '' },
    ])
  })
})

describe('resolveRefType', () => {
  it('命中节点契约时返回类型与出处标签（节点部分用展示名）', () => {
    expect(resolveRefType(['nodes', 'body_a', 'outputs', 'response'], richWorkflow, null))
      .toEqual({ type: 'str', source: 'Body.response' })
    expect(resolveRefType(['nodes', 'loop_a', 'outputs', 'collected'], richWorkflow, null))
      .toEqual({ type: 'list', source: 'Shared · loop · loop_a.collected' })
  })

  it('object 子字段也能解析', () => {
    expect(resolveRefType(['nodes', 'body_a', 'outputs', 'tokens', 'total'], richWorkflow, null))
      .toEqual({ type: 'int', source: 'Body.tokens.total' })
  })

  it('sys / input / state 条目同样可解析', () => {
    expect(resolveRefType(['sys', 'trace_id'], richWorkflow, null)?.type).toBe('str')
    expect(resolveRefType(['input', 'query', 'text'], richWorkflow, null)?.type).toBe('str')
    expect(resolveRefType(['state', 'rows'], richWorkflow, null)?.type).toBe('list')
  })

  it('未命中契约、空路径、null 一律返回 null（调用方回落 str）', () => {
    expect(resolveRefType(['nodes', 'fetch', 'outputs', 'missing'], richWorkflow, null)).toBeNull()
    expect(resolveRefType(['nope', 'x'], richWorkflow, null)).toBeNull()
    expect(resolveRefType([], richWorkflow, null)).toBeNull()
    expect(resolveRefType(null, richWorkflow, null)).toBeNull()
  })

  it('前缀相同但长度不同的路径不算命中', () => {
    expect(resolveRefType(['nodes', 'body_a', 'outputs'], richWorkflow, null)).toBeNull()
  })

  it('有权威 catalog 时以服务端类型为准', () => {
    const catalog: VariableCatalogDTO = {
      sys: [], input: [], config: [], state: [],
      nodes: { body_a: { key: 'body_a', kind: 'llm', outputs: [{ path: ['nodes', 'body_a', 'outputs', 'response'], type: 'json', description: '' }], meta: [], scope: 'global', loop_key: null } },
    }
    expect(resolveRefType(['nodes', 'body_a', 'outputs', 'response'], richWorkflow, catalog))
      .toEqual({ type: 'json', source: 'Body.response' })
  })

  it('catalog 里的未知类型不落到 FieldTypeDTO，返回 null', () => {
    const catalog: VariableCatalogDTO = {
      sys: [{ path: ['sys', 'weird'], type: 'timestamp', description: '' }], input: [], config: [], state: [], nodes: {},
    }
    expect(resolveRefType(['sys', 'weird'], richWorkflow, catalog)).toBeNull()
  })
})

function effectiveOutputs(node: Parameters<typeof effectiveOutputsRaw>[0]) { return effectiveOutputsRaw(node, descriptors) }
function catalogEntries(def: Parameters<typeof catalogEntriesRaw>[0], catalog: Parameters<typeof catalogEntriesRaw>[1]) { return catalogEntriesRaw(def, catalog, descriptors) }
function resolveRefType(path: Parameters<typeof resolveRefTypeRaw>[0], def: Parameters<typeof resolveRefTypeRaw>[1], catalog: Parameters<typeof resolveRefTypeRaw>[2]) { return resolveRefTypeRaw(path, def, catalog, descriptors) }
