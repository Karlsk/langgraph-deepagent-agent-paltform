// @vitest-environment happy-dom
import { describe, expect, it, vi } from 'vitest'
import fixture from '../fixtures/node-descriptors.json'
import { createNodeDefaults, type NodeDescriptorCollectionDTO } from '@/workflow/nodeDescriptors'
import { useNodeDescriptors } from '@/composables/useNodeDescriptors'
import { effectiveOutputs } from '@/workflow/v2Catalog'
import { nodeLabelOf, refLabelOf } from '@/workflow/labels'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
const api = vi.hoisted(() => ({ listNodeDescriptors: vi.fn() }))
vi.mock('@/api/workflow', () => api)
const collection = fixture as unknown as NodeDescriptorCollectionDTO
function copy() { return structuredClone(collection) }

describe('authoritative node semantics', () => {
  it('creates isolated defaults from supplied server data, preserving zero and distinguishing editor placeholders', () => {
    const llm = copy().node_types.find(item => item.type === 'llm')!
    llm.defaults.temperature = 0
    llm.defaults.extra_params = { custom: [1] }
    const first = createNodeDefaults('llm', llm)
    expect(first.config.temperature).toBe(0)
    expect(first.inputs.user_prompt).toBe('')
    ;(first.config.extra_params as { custom: number[] }).custom.push(2)
    expect(createNodeDefaults('llm', llm).config.extra_params).toEqual({ custom: [1] })
    expect(llm.defaults.extra_params).toEqual({ custom: [1] })
    const python = collection.node_types.find(item => item.type === 'python')!
    expect(python.defaults).not.toHaveProperty('code')
    expect(createNodeDefaults('python', python).config.code).toBe('def main():\n    return {}')
    const child = collection.node_types.find(item => item.type === 'subworkflow')!
    expect(child.defaults).not.toHaveProperty('inputs_mapping')
    expect(createNodeDefaults('subworkflow', child).config.inputs_mapping).toEqual({})
    expect(first.outputs).toEqual([])
  })
  it('uses supplied defaults for implicit outputs while retaining explicit Python/child declarations', () => {
    const altered = copy()
    altered.node_types.find(item => item.type === 'llm')!.default_outputs[0].key = 'server_response'
    expect(effectiveOutputs({ type: 'llm', outputs: [] }, altered).map(field => field.key)).toContain('server_response')
    const outputs = richWorkflow.nodes[0].outputs
    expect(effectiveOutputs({ type: 'python', outputs }, altered)).toEqual(outputs)
    expect(effectiveOutputs({ type: 'subworkflow', outputs }, altered)).toEqual(outputs)
    expect(effectiveOutputs({ type: 'llm', outputs: [] }, null)).toEqual([])
  })
  it('rejects mismatched registration identity', () => {
    expect(() => createNodeDefaults('http', collection.node_types.find(item => item.type === 'llm')!)).toThrow()
  })
  it('retries failed and malformed loads, retaining the last successful snapshot without claiming authority', async () => {
    api.listNodeDescriptors.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(copy()).mockResolvedValueOnce({ revision: 'bad', node_types: [{}] }).mockResolvedValueOnce(copy())
    const state = useNodeDescriptors()
    await state.load()
    expect(state.error.value).toBeTruthy()
    expect(state.authoritative.value).toBe(false)
    await state.load()
    expect(state.revision.value).toBe(collection.revision)
    const saved = structuredClone(state.collection.value)
    await state.refresh()
    expect(state.error.value).toBeTruthy()
    expect(state.authoritative.value).toBe(false)
    expect(state.collection.value).toEqual(saved)
    await state.load()
    expect(state.authoritative.value).toBe(true)
    expect(api.listNodeDescriptors).toHaveBeenCalledTimes(4)
  })
  it('ignores late responses and installs detached values', async () => {
    let release!: (value: NodeDescriptorCollectionDTO) => void
    api.listNodeDescriptors.mockReturnValueOnce(new Promise(resolve => { release = resolve })).mockResolvedValueOnce({ ...copy(), revision: 'newer' })
    const state = useNodeDescriptors()
    const pending = state.refresh()
    await state.refresh()
    release({ ...copy(), revision: 'older' })
    await pending
    expect(state.revision.value).toBe('newer')
    const response = copy()
    api.listNodeDescriptors.mockResolvedValueOnce(response)
    await state.refresh()
    response.node_types[0].defaults.corrupted = true
    expect(state.descriptors.value[0].defaults).not.toHaveProperty('corrupted')
  })
  it('disambiguates repeated display names without altering reference identity', () => {
    const definition = cloneWorkflow(richWorkflow)
    definition.nodes[0].type = 'http'
    definition.nodes[0].name = definition.nodes[1].name = 'Same'
    expect(nodeLabelOf(definition, 'fetch')).toContain('http')
    expect(nodeLabelOf(definition, 'loop_a')).toContain('loop')
    const path = ['nodes', 'fetch', 'outputs', 'answer']
    expect(refLabelOf(definition, path)).toContain('fetch')
    expect(path).toEqual(['nodes', 'fetch', 'outputs', 'answer'])
  })
})
