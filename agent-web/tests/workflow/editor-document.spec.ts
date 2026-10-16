import { beforeEach, describe, expect, it, vi } from 'vitest'
import { watch } from 'vue'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import { useWorkflowDesignerV2 } from '@/composables/useWorkflowDesignerV2'

const api = vi.hoisted(() => ({ getWorkflow: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('@/utils/notify', () => ({ notifySuccess: vi.fn() }))
beforeEach(() => api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow)))

describe('Spec 04 atomic document installation', () => {
  it('immediately reprojects one complete document and treats restored content as clean', async () => {
    const state = useWorkflowDesignerV2(); await state.load('rich')
    const installations: string[] = []
    const stop = watch(state.definition, value => installations.push(JSON.stringify(value)), { flush: 'sync' })
    const next = cloneWorkflow(state.definition.value!)
    next.nodes[0].name = 'Renamed'; next.outputs = []
    state.updateDefinition(next)
    expect(state.nodes.value[0].data?.node.name).toBe('Renamed')
    expect(state.definition.value?.outputs).toEqual([])
    expect(installations).toHaveLength(1)
    state.updateDefinition(cloneWorkflow(richWorkflow))
    expect(state.isDirty.value).toBe(false)
    const count = installations.length
    state.updateDefinition(cloneWorkflow(richWorkflow))
    expect(installations).toHaveLength(count)
    stop()
  })
  it.each(['duplicate', 'reserved', 'dangling-edge', 'malformed-ref'])('rejects %s replacement without losing either input or the current document', async kind => {
    const state = useWorkflowDesignerV2(); await state.load('rich')
    const next = cloneWorkflow(richWorkflow)
    if (kind === 'duplicate') next.nodes.push(cloneWorkflow(richWorkflow).nodes[0])
    if (kind === 'reserved') next.nodes[0].key = 'END'
    if (kind === 'dangling-edge') next.edges[0].target = 'missing'
    if (kind === 'malformed-ref') next.nodes[0].inputs.prompt = { ref: 'nodes.fetch.outputs.answer' }
    const raw = JSON.stringify(next)
    state.replaceDefinition(next)
    expect(state.definition.value).toEqual(richWorkflow)
    expect(state.fieldIssues.value.length).toBeGreaterThan(0)
    expect(JSON.stringify(next)).toBe(raw)
  })
  it('keeps deleted semantic references repairable and preserves duplicate edges and opaque fields', async () => {
    const state = useWorkflowDesignerV2(); await state.load('rich')
    const next = cloneWorkflow(richWorkflow)
    next.edges.push({ ...next.edges[0] })
    next.nodes[0].inputs.missing = { ref: ['nodes', 'deleted', 'outputs', 'answer'] }
    next.nodes[0].config.opaque = { nullable: null, zero: 0, disabled: false }
    state.replaceDefinition(next)
    expect(state.definition.value).toEqual(next)
    state.updateNodes(state.nodes.value.map(n => n.id === 'fetch' ? { ...n, position: { x: 40, y: 90 } } : n))
    expect(state.definition.value?.edges).toEqual(next.edges)
    expect(state.definition.value?.nodes[0]).toEqual(next.nodes[0])
  })
})

it('rejects a malformed single-node binding and recovers by resubmitting the clean document', async () => {
  const state = useWorkflowDesignerV2(); await state.load('rich')
  const node = cloneWorkflow(richWorkflow).nodes[0]
  node.inputs.value = { ref: 42 }
  expect(state.updateNodeJson('fetch', node)).toBe(false)
  expect(state.definition.value?.nodes[0]).toEqual(richWorkflow.nodes[0])
  state.replaceDefinition(cloneWorkflow(richWorkflow))
  expect(state.fieldIssues.value).toEqual([])
  expect(state.isDirty.value).toBe(false)
})
