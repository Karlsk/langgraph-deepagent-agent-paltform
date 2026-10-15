// @vitest-environment happy-dom
import { describe, expect, it, vi } from 'vitest'
import { effectScope, ref } from 'vue'
import { createBlankWorkflow } from '@/workflow/v2Model'
import { provisionalCandidates, isVariableCandidates, type VariableConsumerDTO } from '@/workflow/variableCandidates'
import { useVariableCandidates } from '@/composables/useVariableCandidates'
const validate = vi.hoisted(() => vi.fn())
vi.mock('@/api/workflow', () => ({ validateWorkflow: validate }))
const definition = { ...createBlankWorkflow('candidate_web', 'task'), inputs: [{ key: 'text', type: 'str' as const, required: true, description: '' },
  { key: 'count', type: 'int' as const, required: true, description: '' }], state: { count: { type: 'int' as const, default: 0, reducer: 'last' as const } } }
const consumer: VariableConsumerDTO = { node_key: 'writer', field_path: ['nodes', '0', 'inputs', 'value'], phase: 'input', binding_mode: 'ref' }
const candidate = { path: ['input', 'text'], label: 'input.text', source: 'input' as const, type: 'str' as const, available: true, reason: null, declaration_path: ['inputs', '0'] }
function preview(revision: string, label: string) { return { definition, catalog: { sys: [], input: [], config: [], state: [], nodes: {} }, warnings: [], candidates: { revision: revision.repeat(64), entries: [{ ...candidate, label }] } } }
function deferred<T>() { let resolve!: (value: T) => void; const promise = new Promise<T>(done => { resolve = done }); return { promise, resolve } }

describe('consumer candidate projections', () => {
  it('keeps nodes unproved while filtering declaration-only local types and respecting template mode', () => {
    const draft = { ...definition, nodes: [{ key: 'writer', name: '', type: 'python', inputs: {}, config: {}, outputs: [{ key: 'result', type: 'str' as const, required: true, description: '' }], is_answer: false }] }
    const entries = provisionalCandidates(draft, null, consumer, ['str'])
    expect(entries.find(entry => entry.path.join('.') === 'input.text')?.available).toBe(true)
    expect(entries.find(entry => entry.path.join('.') === 'input.count')?.available).toBe(false)
    expect(entries.find(entry => entry.path.join('.') === 'writer.result' || entry.path.join('.') === 'nodes.writer.outputs.result')?.available).toBe(false)
    expect(provisionalCandidates(draft, null, { ...consumer, binding_mode: 'template' }, ['str']).find(entry => entry.path.join('.') === 'input.count')?.available).toBe(true)
    expect(provisionalCandidates(draft, null, consumer, []).some(entry => entry.available)).toBe(false)
  })
  it('rejects malformed projections instead of inventing authoritative empty candidates', () => {
    expect(isVariableCandidates(preview('a', 'first').candidates)).toBe(true)
    for (const value of [{ revision: '', entries: [] }, { revision: 'a'.repeat(64), entries: [{ ...candidate, source: 'secrets' }] },
      { revision: 'a'.repeat(64), entries: [{ ...candidate, path: ['secrets', 'credential'] }] },
      { revision: 'a'.repeat(64), entries: [{ ...candidate, type: 'union' }] },
      { revision: 'a'.repeat(64), entries: [{ ...candidate, available: 'true' }] }]) expect(isVariableCandidates(value)).toBe(false)
  })
  it('invalidates synchronously and ignores late responses for old document, descriptor and consumer identities', async () => {
    const scope = effectScope()
    const request = ref({ definition, consumer })
    const descriptors = ref('descriptor-a')
    const state = scope.run(() => useVariableCandidates(() => request.value, () => descriptors.value))!
    const first = deferred<ReturnType<typeof preview>>()
    const second = deferred<ReturnType<typeof preview>>()
    validate.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise)
    const a = state.refresh()
    request.value = { definition: { ...definition, description: 'changed' }, consumer: { ...consumer, binding_mode: 'template' } }
    const b = state.refresh()
    second.resolve(preview('b', 'new'))
    await b
    expect(state.authoritative.value).toBe(true)
    expect(state.entries.value[0]?.label).toBe('new')
    first.resolve(preview('a', 'old'))
    await a
    expect(state.entries.value[0]?.label).toBe('new')
    descriptors.value = 'descriptor-b'
    expect(state.authoritative.value).toBe(false)
    expect(state.entries.value).toEqual([])
    scope.stop()
  })
  it('exposes failure and preserves the request document without using stale authority', async () => {
    const scope = effectScope()
    const state = scope.run(() => useVariableCandidates(() => ({ definition, consumer })))!
    validate.mockRejectedValueOnce(new Error('invalid draft'))
    await state.refresh()
    expect(state.authoritative.value).toBe(false)
    expect(state.error.value).toBeTruthy()
    expect(state.entries.value).toEqual([])
    expect(definition.inputs[0]?.key).toBe('text')
    scope.stop()
  })
})
