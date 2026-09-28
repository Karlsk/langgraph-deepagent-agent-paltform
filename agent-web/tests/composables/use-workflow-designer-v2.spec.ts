import { beforeEach, describe, expect, it, vi } from 'vitest'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import { useWorkflowDesignerV2 } from '@/composables/useWorkflowDesignerV2'
import { mapV2Issues } from '@/workflow/v2Issues'

const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('@/utils/notify', () => ({ notifySuccess: vi.fn(), notifyError: vi.fn() }))

beforeEach(() => {
  vi.clearAllMocks()
  api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow))
  api.validateWorkflow.mockResolvedValue({ definition: cloneWorkflow(richWorkflow), catalog: {}, warnings: [] })
  api.saveWorkflow.mockResolvedValue({ ...cloneWorkflow(richWorkflow), status: 'draft', version: 8 })
})

describe('v2 designer document', () => {
  it('loads a complete v2 definition and keeps non-graph fields when moving a node', async () => {
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    expect(state.nodes.value[0].id).toBe('fetch')
    state.updateNodes(state.nodes.value.map((node) => node.id === 'fetch' ? { ...node, position: { x: 90, y: 91 } } : node))
    expect(state.definition.value?.secrets).toEqual(richWorkflow.secrets)
    expect(state.definition.value?.nodes[0].config).toEqual(richWorkflow.nodes[0].config)
    expect(state.definition.value?.ui_layout.nodes?.fetch).toMatchObject({ x: 90, y: 91 })
    expect(state.isDirty.value).toBe(true)
  })

  it('merges a later document edit with a canvas move using the original projection baseline', async () => {
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    const next = cloneWorkflow(state.definition.value!)
    next.nodes[0].config.plugin_setting = { enabled: false, count: 3 }
    state.updateDefinition(next)
    state.updateNodes(state.nodes.value.map((node) => node.id === 'fetch'
      ? { ...node, position: { x: 101, y: 102 } } : node))
    expect(state.definition.value?.nodes[0].config.plugin_setting).toEqual({ enabled: false, count: 3 })
    expect(state.definition.value?.ui_layout.nodes?.fetch).toMatchObject({ x: 101, y: 102 })
  })

  it('rejects old or malformed documents before any write', async () => {
    api.getWorkflow.mockResolvedValueOnce({ workflow_id: 'old', state_schema: {}, nodes: [], edges: [] })
    const state = useWorkflowDesignerV2()
    await state.load('old')
    expect(state.canSave.value).toBe(false)
    await state.save()
    expect(api.validateWorkflow).not.toHaveBeenCalled()
    expect(api.saveWorkflow).not.toHaveBeenCalled()
    expect(state.fieldIssues.value[0].message).toMatch(/v2|解析/)
  })

  it('rejects a v2-shaped document with incomplete node data', async () => {
    const broken = cloneWorkflow(richWorkflow) as unknown as Record<string, unknown>
    broken.nodes = [{ key: 'fetch', name: 'Fetch' }]
    api.getWorkflow.mockResolvedValueOnce(broken)
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    expect(state.canSave.value).toBe(false)
    await state.save()
    expect(api.validateWorkflow).not.toHaveBeenCalled()
  })

  it('previews the full edited document before PUT and accepts the PUT version', async () => {
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    state.updateDefinition({ ...state.definition.value!, description: 'changed' })
    await state.save()
    expect(api.validateWorkflow).toHaveBeenCalledWith(expect.objectContaining({ description: 'changed', secrets: richWorkflow.secrets }))
    expect(api.saveWorkflow).toHaveBeenCalledWith('rich', expect.objectContaining({ description: 'changed', secrets: richWorkflow.secrets }))
    expect(api.validateWorkflow.mock.invocationCallOrder[0]).toBeLessThan(api.saveWorkflow.mock.invocationCallOrder[0])
    expect(state.definition.value?.version).toBe(8)
    expect(state.isDirty.value).toBe(false)
  })

  it.each(['validate', 'save'] as const)('keeps unsaved edits after %s rejects with a located issue', async (step) => {
    const issue = { field: 'nodes/0/config/extra', message: '配置无效', code: 'NODE_POLICY_INVALID' }
    api[step === 'validate' ? 'validateWorkflow' : 'saveWorkflow'].mockRejectedValueOnce({ response: { status: 422, data: { data: { metadata: { issues: [issue] } } } } })
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    state.updateDefinition({ ...state.definition.value!, description: 'unsaved' })
    await state.save()
    expect(state.definition.value?.description).toBe('unsaved')
    expect(state.isDirty.value).toBe(true)
    expect(state.fieldIssues.value[0]).toMatchObject({ nodeKey: 'fetch', field: issue.field, code: issue.code })
    expect(api.saveWorkflow).toHaveBeenCalledTimes(step === 'validate' ? 0 : 1)
  })

  it('keeps canvas edits and reports a merge conflict', async () => {
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    state.updateDefinition({ ...state.definition.value!, edges: [...state.definition.value!.edges].reverse() })
    state.updateEdges(state.edges.value.map((edge) => ({ ...edge, data: undefined })))
    expect(state.isDirty.value).toBe(true)
    expect(state.fieldIssues.value[0].message).toMatch(/冲突|来源/)
  })

  it('maps unknown plugin extras and edge indexes to the right controls', () => {
    const mapped = mapV2Issues([
      { field: 'nodes/0/config/extra', code: 'NODE_POLICY_INVALID', message: 'extra' },
      { field: 'edges/1/condition/right', code: 'REF_INVALID', message: 'bad ref' },
    ], richWorkflow)
    expect(mapped[0]).toMatchObject({ panel: 'node', nodeKey: 'fetch' })
    expect(mapped[1]).toMatchObject({ panel: 'edge', edgeId: 'v2-edge-1' })
  })

  it('renames a node key through the document reference rewrite', async () => {
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    state.renameNode('fetch', 'fetch_v2')
    expect(state.definition.value?.entry_point).toBe('fetch_v2')
    expect(state.definition.value?.edges[0].source).toBe('fetch_v2')
    expect(state.definition.value?.nodes[1].config.items).toEqual({ ref: ['nodes', 'fetch_v2', 'outputs', 'answer'] })
    expect(state.nodes.value[0].id).toBe('fetch_v2')
  })
})
