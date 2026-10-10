import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useWorkflowDesignerV2 } from '@/composables/useWorkflowDesignerV2'
import * as projection from '@/workflow/v2Graph'
import { cloneWorkflow, createBlankWorkflow } from '@/workflow/v2Model'
import { parseSnippetJson } from '@/workflow/v2Snippet'
import { document } from '../fixtures/snippet'
import { richWorkflow } from '../fixtures/workflow-v2'
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCatalog: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('@/utils/notify', () => ({ notifySuccess: vi.fn() }))
beforeEach(() => { vi.restoreAllMocks(); api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow)) })

describe('snippet isolated atomic append', () => {
  it('appends only patch components, translates the group, retains defaults and layout attributes', async () => {
    const s = useWorkflowDesignerV2(); await s.load('rich')
    const patch = document()
    patch.nodes.push({ ...patch.nodes[0], key: 'second', config: { unknown: { n: 9007199254740991, escaped: '$${config.x}' } } })
    patch.edges = [{ source: 'copied', target: 'second', condition: null, label: 'kept' }]
    patch.layout.second = { x: 50, y: 70, collapsed: true }
    s.applySnippetPatch(patch, { x: 100, y: 200 })
    expect(s.definition.value!.nodes.slice(0, 3)).toEqual(richWorkflow.nodes)
    expect(s.definition.value!.edges.slice(0, 3)).toEqual(richWorkflow.edges)
    expect(s.definition.value!.ui_layout.nodes!.copied).toEqual({ x: 100, y: 200, color: 'opaque' })
    expect(s.definition.value!.ui_layout.nodes!.second).toEqual({ x: 140, y: 250, collapsed: true })
    expect(s.definition.value!.entry_point).toBe('fetch')
    expect(s.definition.value!.status).toBe('published'); expect(s.definition.value!.version).toBe(7)
    expect(s.definition.value!.config).toEqual(richWorkflow.config)
    expect(s.definition.value!.secrets).toEqual(richWorkflow.secrets)
    expect(s.definition.value!.nodes[3].outputs[0]).not.toHaveProperty('default')
    expect(s.definition.value!.nodes[3].outputs[1]).toHaveProperty('default', null)
    expect(s.baseline.value).toEqual(s.definition.value); expect(s.isDirty.value).toBe(true)
    patch.nodes[0].config.mutated = true
    expect(s.definition.value!.nodes[3].config).not.toHaveProperty('mutated')
  })
  it('uses projection fallback per missing axis before one group translation, preserving extras', () => {
    const s = useWorkflowDesignerV2(); s.startNew(); s.replaceDefinition(createBlankWorkflow('empty', 'task'))
    const patch = document(); patch.nodes.push({ ...patch.nodes[0], key: 'second' }); patch.layout = { copied: { y: 20, collapsed: true } }
    s.applySnippetPatch(patch, { x: -50, y: 100 })
    expect(s.definition.value!.ui_layout.nodes!.copied).toEqual({ x: -50, y: 120, collapsed: true })
    expect(s.definition.value!.ui_layout.nodes!.second).toEqual({ x: 150, y: 100 })
    expect(s.definition.value!.entry_point).toBe('')
  })
  it('also supports constructor when the target has no nodes layout map at all', () => {
    const s = useWorkflowDesignerV2(); s.startNew(); const patch = document(); patch.nodes[0].key = 'constructor'; patch.layout = {}
    expect(s.definition.value!.ui_layout).not.toHaveProperty('nodes')
    s.applySnippetPatch(patch, { x: 100, y: 200 })
    expect(s.definition.value!.ui_layout.nodes!['constructor']).toEqual({ x: 100, y: 200 })
  })
  it('uses real projection fallback for the valid constructor key with absent layout', () => {
    const s = useWorkflowDesignerV2(); s.startNew(); const target = createBlankWorkflow('empty', 'task'); target.ui_layout.nodes = {}; s.replaceDefinition(target)
    const patch = document(); patch.nodes[0].key = 'constructor'; patch.layout = {}
    const candidate = createBlankWorkflow('empty', 'task'); candidate.nodes = patch.nodes; candidate.ui_layout.nodes = {}
    expect(projection.definitionToV2Graph(candidate).nodes[0].position).toEqual({ x: 0, y: 0 })
    s.applySnippetPatch(patch, { x: 100, y: 200 })
    expect(Object.hasOwn(s.definition.value!.ui_layout.nodes!, 'constructor')).toBe(true)
    expect(s.definition.value!.ui_layout.nodes!['constructor']).toEqual({ x: 100, y: 200 })
  })
  it('preserves own constructor layout records, missing-axis fallback and unknown config literals', () => {
    const s = useWorkflowDesignerV2(); s.startNew(); const target = createBlankWorkflow('empty', 'task'); target.ui_layout.nodes = {}; s.replaceDefinition(target)
    const patch = document(); patch.nodes[0].key = 'constructor'; patch.nodes[0].config = { constructor: { opaque: 12 } }; patch.layout = { constructor: { y: 20, color: 'kept' } }
    s.applySnippetPatch(patch, { x: 100, y: 200 })
    expect(s.definition.value!.ui_layout.nodes!['constructor']).toEqual({ x: 100, y: 200, color: 'kept' })
    expect(s.definition.value!.nodes[0].config).toEqual({ constructor: { opaque: 12 } })
    expect(s.nodes.value[0].position).toMatchObject({ x: 100, y: 200 })
  })
  it('projection failure leaves all state unchanged including catalog, dirty, baseline and revision', async () => {
    const s = useWorkflowDesignerV2(); await s.load('rich')
    s.catalog.value = { sys: [], input: [], config: [], state: [], nodes: {} }
    s.previewWarnings.value = ['retained']
    const before = JSON.stringify([s.definition.value, s.nodes.value, s.edges.value, s.baseline.value, s.catalog.value, s.previewWarnings.value, s.isDirty.value, s.fieldIssues.value])
    vi.spyOn(projection, 'definitionToV2Graph').mockImplementation(() => { throw new Error('projection failure') })
    expect(() => s.applySnippetPatch(document(), { x: 100, y: 200 })).toThrow('projection failure')
    expect(JSON.stringify([s.definition.value, s.nodes.value, s.edges.value, s.baseline.value, s.catalog.value, s.previewWarnings.value, s.isDirty.value, s.fieldIssues.value])).toBe(before)
  })
  it.each(['saving', 'loading', 'validating', 'conflict'] as const)('refuses applying during %s lock', async lock => {
    const s = useWorkflowDesignerV2(); await s.load('rich')
    const before = JSON.stringify(s.definition.value)
    if (lock === 'conflict') s.graphConflict.value = true
    else if (lock === 'saving') s.isSaving.value = true
    else if (lock === 'loading') s.isLoading.value = true
    else s.isValidating.value = true
    expect(() => s.applySnippetPatch(document(), { x: 0, y: 0 })).toThrow()
    expect(JSON.stringify(s.definition.value)).toBe(before)
  })
})

describe('pasted snippet JSON fidelity', () => {
  it('retains representable nested literals and absence/null independently', () => {
    const parsed = parseSnippetJson(JSON.stringify(document())) as ReturnType<typeof document>
    expect(parsed.nodes[0].outputs[0]).not.toHaveProperty('default')
    expect(parsed.nodes[0].outputs[1].default).toBeNull()
    expect(parsed.nodes[0].config).toEqual(document().nodes[0].config)
  })
  it.each(['9007199254740993', '-9007199254740993', '9007199254740993.0', '-9007199254740993.00', '9.007199254740993e15', '900719925474099300e-2', '1e999', 'NaN', 'Infinity'])('rejects numeric input %s before a lossy conversion', literal => {
    expect(() => parseSnippetJson(`{"config":{"n":${literal}}}`)).toThrow()
  })
  it.each(['{"x":1,"x":2}', '{"config":{"x":1,"\\u0078":2}}', '{"x":"\\ud800"}', '{"x":"\\udfff"}'])('rejects duplicate keys and invalid Unicode instead of normalizing %s', text => {
    expect(() => parseSnippetJson(text)).toThrow()
  })
  it('allows independent nested keys and valid escaped surrogate pairs', () => {
    expect(parseSnippetJson('{"x":1,"config":{"x":2},"unicode":"\\ud83d\\ude00"}')).toEqual({ x: 1, config: { x: 2 }, unicode: '😀' })
  })
  it('does not treat digits in escaped strings as number tokens', () => {
    expect(parseSnippetJson('{"text":"\\\"9007199254740993\\\"","n":9007199254740991}')).toEqual({ text: '"9007199254740993"', n: 9007199254740991 })
  })
})
