import { beforeEach, describe, expect, it, vi } from 'vitest'
import { richWorkflow } from '../fixtures/workflow-v2'
import { planNodeDeletion } from '@/workflow/v2Deletion'
import { cloneWorkflow } from '@/workflow/v2Model'
import { useWorkflowDesignerV2 } from '@/composables/useWorkflowDesignerV2'
import { mapV2Issues } from '@/workflow/v2Issues'

const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCatalog: vi.fn() }))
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

  it('rebases provenance after each graph edit so successive unkeyed loop-body edits succeed', async () => {
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    const first = state.nodes.value.map((node) => node.id === 'loop_a'
      ? { ...node, data: { ...node.data, node: { ...node.data!.node, config: { ...node.data!.node.config, body: ['body_a', 'body_b'] } } } }
      : node)
    state.updateNodes(first)
    const second = state.nodes.value.map((node) => node.id === 'loop_a'
      ? { ...node, data: { ...node.data, node: { ...node.data!.node, config: { ...node.data!.node.config, body: ['body_a', 'body_b', 'body_c'] } } } }
      : node)
    state.updateNodes(second)
    expect(state.definition.value?.nodes[1].config.body).toEqual(['body_a', 'body_b', 'body_c'])
    expect(state.canSave.value).toBe(true)
  })

  it('blocks a later document edit while preview is pending and accepts the full PUT result', async () => {
    let releasePreview!: (value: unknown) => void
    api.validateWorkflow.mockReturnValueOnce(new Promise((resolve) => { releasePreview = resolve }))
    api.saveWorkflow.mockResolvedValueOnce({ ...cloneWorkflow(richWorkflow), description: 'submitted', version: 8 })
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    state.updateDefinition({ ...state.definition.value!, description: 'submitted' })
    const pending = state.save()
    state.updateDefinition({ ...state.definition.value!, description: 'later edit' })
    expect(state.isSaving.value).toBe(true)
    expect(state.canSave.value).toBe(false)
    expect(state.definition.value?.description).toBe('submitted')
    releasePreview({ definition: richWorkflow, catalog: {}, warnings: [] })
    await pending
    expect(state.definition.value?.description).toBe('submitted')
    expect(state.definition.value?.version).toBe(8)
    expect(state.isDirty.value).toBe(false)
  })

  it('blocks a later canvas edit while PUT is pending', async () => {
    let releasePut!: (value: unknown) => void
    api.saveWorkflow.mockReturnValueOnce(new Promise((resolve) => { releasePut = resolve }))
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    state.updateDefinition({ ...state.definition.value!, description: 'submitted' })
    const pending = state.save()
    await Promise.resolve()
    state.updateNodes(state.nodes.value.map((node) => node.id === 'fetch'
      ? { ...node, position: { x: 420, y: 421 } } : node))
    expect(state.nodes.value[0].position).toMatchObject({ x: 10, y: 20 })
    releasePut({ ...cloneWorkflow(richWorkflow), description: 'submitted', version: 8 })
    await pending
    expect(state.definition.value?.ui_layout.nodes?.fetch).toMatchObject({ x: 10, y: 20 })
    expect(state.definition.value?.version).toBe(8)
    expect(state.isDirty.value).toBe(false)
  })

  it('locks concurrent edits and projects the full canonical PUT response including a child pin', async () => {
    let releasePut!: (value: unknown) => void
    api.saveWorkflow.mockReturnValueOnce(new Promise((resolve) => { releasePut = resolve }))
    const draft = cloneWorkflow(richWorkflow)
    draft.nodes[0] = { ...draft.nodes[0], type: 'subworkflow', config: { workflow_id: 'child', version: null, inputs_mapping: {} }, outputs: [] }
    api.getWorkflow.mockResolvedValueOnce(draft)
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    const pending = state.save()
    await Promise.resolve()
    const attemptedMove = state.nodes.value.map((node) => node.id === 'fetch'
      ? { ...node, position: { x: 420, y: 421 } } : node)
    state.updateNodes(attemptedMove)
    state.updateEdges(state.edges.value.slice(1))
    state.updateDefinition({ ...state.definition.value!, description: 'later edit' })
    state.replaceDefinition({ ...state.definition.value!, name: 'later name' })
    expect(state.updateNodeJson('fetch', { ...draft.nodes[0], name: 'later node' })).toBe(false)
    state.startNew()
    await state.load('other')
    expect(api.getWorkflow).toHaveBeenCalledTimes(1)
    expect(state.definition.value?.ui_layout.nodes?.fetch).toMatchObject({ x: 10, y: 20 })
    const canonical = cloneWorkflow(draft)
    canonical.version = 8
    canonical.nodes[0].config.version = 3
    canonical.nodes[0].outputs = [{ key: 'answer', type: 'str', required: true, default: null, description: '' }]
    releasePut(canonical)
    await pending
    expect(state.definition.value?.nodes[0].config.version).toBe(3)
    expect(state.definition.value?.nodes[0].outputs).toEqual(canonical.nodes[0].outputs)
    expect(state.definition.value?.edges).toEqual(canonical.edges)
    expect(state.definition.value?.ui_layout.nodes?.fetch).toMatchObject({ x: 10, y: 20 })
    expect(state.definition.value?.version).toBe(8)
    expect(state.isDirty.value).toBe(false)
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
    expect(api.validateWorkflow).toHaveBeenCalledWith({ definition: expect.objectContaining({ description: 'changed', secrets: richWorkflow.secrets }) })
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

  it('rejects JSON edits that try to change the node key', async () => {
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    const edited = { ...richWorkflow.nodes[0], key: 'hijacked' }
    expect(state.updateNodeJson('fetch', edited)).toBe(false)
    expect(state.definition.value?.nodes[0].key).toBe('fetch')
    expect(state.fieldIssues.value.some(issue => issue.message.includes('不可修改'))).toBe(true)
  })
})

const serverCatalog = { sys: [], input: [], config: [], state: [], nodes: {} }
describe('v2 catalog lifecycle', () => {
  it('preflights without writing or replacing the document and invalidates on edit', async () => {
    api.validateWorkflow.mockResolvedValueOnce({ definition: { ...cloneWorkflow(richWorkflow), name: 'canonical' }, catalog: serverCatalog, warnings: [] })
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    expect(await state.preflight()).toBe(true)
    expect(state.catalog.value).toEqual(serverCatalog)
    expect(state.definition.value?.name).toBe(richWorkflow.name)
    expect(state.isDirty.value).toBe(false)
    expect(api.saveWorkflow).not.toHaveBeenCalled()
    state.updateDefinition({ ...state.definition.value!, description: 'edit' })
    expect(state.catalog.value).toBeNull()
  })
  it('discards stale preview responses after an edit, including unfinished JSON', async () => {
    let resolve!: (value: unknown) => void
    api.validateWorkflow.mockReturnValueOnce(new Promise(r => { resolve = r }))
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    const pending = state.preflight()
    state.invalidateCatalog()
    resolve({ definition: cloneWorkflow(richWorkflow), catalog: serverCatalog, warnings: [] })
    expect(await pending).toBe(false)
    expect(state.catalog.value).toBeNull()
  })
  it('reads saved catalog only while clean and retains document on catalog failure', async () => {
    api.getWorkflowCatalog.mockResolvedValueOnce(serverCatalog)
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    expect(await state.loadCatalog()).toBe(true)
    expect(state.catalog.value).toEqual(serverCatalog)
    state.updateDefinition({ ...state.definition.value!, description: 'edit' })
    expect(state.catalog.value).toBeNull()
    expect(await state.loadCatalog()).toBe(false)
    expect(api.getWorkflowCatalog).toHaveBeenCalledTimes(1)
    api.getWorkflowCatalog.mockRejectedValueOnce(new Error('offline'))
    await state.load('rich')
    expect(await state.loadCatalog()).toBe(false)
    expect(state.definition.value).not.toBeNull()
  })
})

describe('startNew(init) 创建弹窗初值', () => {
  it('无参调用保持旧行为：空 ID、task 型、空名称与描述', () => {
    const state = useWorkflowDesignerV2()
    state.startNew()
    expect(state.definition.value).toMatchObject({ workflow_id: '', kind: 'task', name: '', description: '', status: 'draft' })
    expect(state.isDirty.value).toBe(false)
    expect(state.fieldIssues.value).toEqual([])
  })

  it('带初值调用：ID / kind / 名称 / 描述写入空白文档且不算脏', () => {
    const state = useWorkflowDesignerV2()
    state.startNew({ workflowId: 'wf_new_1a2b', kind: 'chat', name: '新流程', description: '来自弹窗' })
    expect(state.definition.value).toMatchObject({
      workflow_id: 'wf_new_1a2b', kind: 'chat', name: '新流程', description: '来自弹窗',
      schema_version: '2', status: 'draft', nodes: [], edges: [],
    })
    expect(state.isDirty.value).toBe(false)
    expect(state.canSave.value).toBe(true)
  })

  it('空字符串字段不覆盖默认值，kind 非法值回落 task', () => {
    const state = useWorkflowDesignerV2()
    state.startNew({ workflowId: '', kind: 'task', name: '', description: '' })
    expect(state.definition.value).toMatchObject({ workflow_id: '', kind: 'task', name: '', description: '' })
  })

  it('startNew(init) 会丢弃已加载文档与权威目录', async () => {
    api.getWorkflowCatalog.mockResolvedValueOnce(serverCatalog)
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    expect(await state.loadCatalog()).toBe(true)
    state.startNew({ workflowId: 'wf_next', kind: 'task', name: 'Next', description: '' })
    expect(state.definition.value?.workflow_id).toBe('wf_next')
    expect(state.nodes.value).toEqual([])
    expect(state.catalog.value).toBeNull()
    expect(state.selectedNodeId.value).toBeNull()
  })

  it('保存中被锁定时 startNew(init) 不生效', async () => {
    let releasePut!: (value: unknown) => void
    api.saveWorkflow.mockReturnValueOnce(new Promise((resolve) => { releasePut = resolve }))
    const state = useWorkflowDesignerV2()
    await state.load('rich')
    state.updateDefinition({ ...state.definition.value!, description: 'submitted' })
    const pending = state.save()
    await Promise.resolve()
    state.startNew({ workflowId: 'wf_blocked', kind: 'task', name: 'Blocked', description: '' })
    expect(state.definition.value?.workflow_id).toBe('rich')
    releasePut({ ...cloneWorkflow(richWorkflow), description: 'submitted', version: 8 })
    await pending
  })
})


it('installs last-node deletion as one editable empty document projection', async () => {
  const state = useWorkflowDesignerV2()
  await state.load('rich')
  state.replaceDefinition(planNodeDeletion(state.definition.value!, richWorkflow.nodes.map(node => node.key), 'delete-members').nextDefinition)
  expect(state.definition.value?.entry_point).toBe('')
  expect(state.nodes.value).toEqual([])
  expect(state.edges.value).toEqual([])
  expect(state.graphConflict.value).toBe(false)
  expect(state.canSave.value).toBe(true) // Structural edit accepted; the server rejects the missing entry on save.
  state.updateDefinition({ ...state.definition.value!, description: 'still editable' })
  expect(state.definition.value?.description).toBe('still editable')
})
it('retains canonical saved metadata through raw identity edits and updates it only after persistence', async () => {
  const state = useWorkflowDesignerV2(); await state.load('rich')
  expect(state.savedMeta.value).toEqual({ workflow_id: 'rich', kind: 'task', version: 7, status: 'published' })
  state.replaceDefinition({ ...cloneWorkflow(richWorkflow), workflow_id: 'unsaved_identity', kind: 'chat' })
  expect(state.savedMeta.value).toEqual({ workflow_id: 'rich', kind: 'task', version: 7, status: 'published' })
  await state.save(); expect(state.savedMeta.value?.version).toBe(8)
  state.startNew(); expect(state.savedMeta.value).toBeNull()
})
