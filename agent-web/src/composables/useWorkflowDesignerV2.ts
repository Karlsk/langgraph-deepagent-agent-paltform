import { computed, readonly, ref, shallowRef } from 'vue'
import { getWorkflow, getWorkflowCatalog, saveWorkflow, validateWorkflow } from '@/api/workflow'
import { notifySuccess } from '@/utils/notify'
import { applyV2Graph, definitionToV2Graph, type V2GraphEdge, type V2GraphNode } from '@/workflow/v2Graph'
import type { SnippetPatchDTO } from '@/workflow/v2Snippet'
import { cloneV2Value, cloneWorkflow, createBlankWorkflow, type VariableCatalogDTO, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { createEditorHistory, commitEditorHistory, undoEditorHistory, redoEditorHistory, replaceEditorHistoryPresent, type EditorHistoryState } from '@/workflow/editorHistory'
import { assembleEditorDocument, type EditorDocumentMeta } from '@/workflow/editorDocument'
import { documentStructureIssue, editableFingerprint, getEditableContent } from '@/workflow/editorDocument'
import { issuesFromV2Error, mapV2Issues, type LocatedV2Issue } from '@/workflow/v2Issues'

export interface NewWorkflowInit {
  workflowId?: string
  kind?: 'chat' | 'task'
  name?: string
  description?: string
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

// Only protect the renderer's structural assumptions. Semantic constraints,
// unknown component keys and ref/SecretRef validity remain server concerns.
function isFieldList(value: unknown): boolean {
  return Array.isArray(value) && value.every(field => isRecord(field)
    && typeof field.key === 'string' && typeof field.type === 'string'
    && (field.fields === undefined || field.fields === null || isFieldList(field.fields)))
}

function isNode(value: unknown): value is WorkflowDefinitionV2DTO['nodes'][number] {
  return isRecord(value) && typeof value.key === 'string' && typeof value.type === 'string'
    && typeof value.name === 'string' && isRecord(value.inputs) && isRecord(value.config)
    && isFieldList(value.outputs) && typeof value.is_answer === 'boolean'
}

function isV2Definition(value: unknown): value is WorkflowDefinitionV2DTO {
  if (!isRecord(value)) return false
  const item = value as Partial<WorkflowDefinitionV2DTO>
  return item.schema_version === '2' && typeof item.workflow_id === 'string'
    && (item.kind === 'task' || item.kind === 'chat') && typeof item.name === 'string'
    && typeof item.description === 'string' && (item.status === 'draft' || item.status === 'published')
    && typeof item.version === 'number' && typeof item.entry_point === 'string'
    && isFieldList(item.inputs) && isFieldList(item.outputs) && Array.isArray(item.nodes)
    && Array.isArray(item.edges) && isRecord(item.features) && isRecord(item.ui_layout)
    && isRecord(item.config) && isRecord(item.secrets) && isRecord(item.state)
    && Object.values(item.state).every(isRecord)
    && typeof item.max_cycles === 'number'
    && item.nodes.every(isNode)
    && item.edges.every((edge) => isRecord(edge) && typeof edge.source === 'string'
      && typeof edge.target === 'string' && (edge.condition === null || isRecord(edge.condition))
      && (edge.label === null || typeof edge.label === 'string'))
}

export function useWorkflowDesignerV2() {
  const savedMeta = shallowRef<EditorDocumentMeta | null>(null)
  function rememberSavedMeta(value: WorkflowDefinitionV2DTO): void {
    savedMeta.value = { workflow_id: value.workflow_id, kind: value.kind, version: value.version, status: value.status }
  }
  const catalog = shallowRef<VariableCatalogDTO | null>(null)
  const previewDefinition = shallowRef<WorkflowDefinitionV2DTO | null>(null)
  const previewWarnings = shallowRef<unknown[]>([])
  const isValidating = ref(false)
  const history = shallowRef<EditorHistoryState | null>(null)
  const publicationRefreshRequired = ref(false)
  const revision = ref(0)
  let requestRevision = 0
  let validationSequence = 0
  let loadRevision = 0
  function savedStamp(value: WorkflowDefinitionV2DTO): string { return JSON.stringify([value.workflow_id, value.kind, value.version, value.status, editableFingerprint(getEditableContent(value))]) }
  let savedDefinition: string | null = null
  let cleanContent: string | null = null
  function invalidateCatalog(): void {
    requestRevision++
    catalog.value = null
    previewDefinition.value = null
    previewWarnings.value = []
  }
  const definition = ref<WorkflowDefinitionV2DTO | null>(null)
  const nodes = shallowRef<V2GraphNode[]>([])
  const edges = shallowRef<V2GraphEdge[]>([])
  const baseline = shallowRef<WorkflowDefinitionV2DTO | null>(null)
  const selectedNodeId = ref<string | null>(null)
  const isDirty = ref(false)
  const isLoading = ref(false)
  const isSaving = ref(false)
  const fieldIssues = ref<LocatedV2Issue[]>([])
  const graphConflict = ref(false)
  const canSave = computed(() => definition.value !== null && !isLoading.value && !isSaving.value && !isValidating.value && !graphConflict.value && !publicationRefreshRequired.value)
  const selectedNode = computed(() => nodes.value.find((node) => node.id === selectedNodeId.value) ?? null)

  function project(next: WorkflowDefinitionV2DTO): void {
    invalidateCatalog()
    const graph = definitionToV2Graph(next)
    revision.value++
    definition.value = cloneWorkflow(next)
    nodes.value = graph.nodes
    edges.value = graph.edges
    baseline.value = graph.baseline
    graphConflict.value = false
  }

  /** 新建空白文档；init 用于承接创建弹窗收集的名称/类型/描述（首存前不落库）。 */
  function startNew(init?: NewWorkflowInit): void {
    if (isSaving.value) return
    loadRevision++
    validationSequence++
    isValidating.value = false
    isLoading.value = false
    selectedNodeId.value = null
    savedDefinition = null
    savedMeta.value = null
    const blank = createBlankWorkflow(init?.workflowId ?? '', init?.kind ?? 'task')
    if (init?.name) blank.name = init.name
    if (init?.description) blank.description = init.description
    publicationRefreshRequired.value = false
    history.value = createEditorHistory(getEditableContent(blank))
    project(blank)
    cleanContent = editableFingerprint(getEditableContent(blank))
    isDirty.value = false
    fieldIssues.value = []
  }

  async function load(workflowId: string, clearBeforeLoad = false): Promise<void> {
    if (isSaving.value) return
    const currentLoad = ++loadRevision
    publicationRefreshRequired.value = false
    validationSequence++
    isValidating.value = false
    invalidateCatalog()
    const startedRevision = requestRevision
    isLoading.value = true
    if (clearBeforeLoad) {
      history.value = null
      definition.value = null
      savedDefinition = null
      savedMeta.value = null
      cleanContent = null
      nodes.value = []
      edges.value = []
      baseline.value = null
      selectedNodeId.value = null
      isDirty.value = false
    }
    fieldIssues.value = []
    try {
      const result = await getWorkflow(workflowId, 'json')
      if (currentLoad !== loadRevision || startedRevision !== requestRevision) return
      if (!isV2Definition(result)) throw new Error('invalid_v2_definition')
      history.value = createEditorHistory(getEditableContent(result))
      project(result)
      rememberSavedMeta(result)
      savedDefinition = savedStamp(result)
      cleanContent = editableFingerprint(getEditableContent(result))
      isDirty.value = false
    } catch {
      if (currentLoad !== loadRevision || startedRevision !== requestRevision) return
      history.value = null
      definition.value = null
      nodes.value = []
      edges.value = []
      baseline.value = null
      fieldIssues.value = mapV2Issues([{ field: 'schema_version', message: '工作流不是可编辑的 v2 定义，或解析失败' }], null)
    } finally {
      if (currentLoad === loadRevision) isLoading.value = false
    }
  }

  function commitDocument(next: WorkflowDefinitionV2DTO): boolean {
    if (isSaving.value || publicationRefreshRequired.value || !isV2Definition(next)) return false
    const issue = documentStructureIssue(next, false)
    if (issue) { fieldIssues.value = mapV2Issues([issue], definition.value); return false }
    const fingerprint = editableFingerprint(getEditableContent(next))
    if (!graphConflict.value && definition.value && fingerprint === editableFingerprint(getEditableContent(definition.value))
      && next.workflow_id === definition.value.workflow_id && next.kind === definition.value.kind) { fieldIssues.value = []; return true }
    const sameContext = definition.value?.workflow_id === next.workflow_id && definition.value?.kind === next.kind
    history.value = history.value && sameContext ? commitEditorHistory(history.value, getEditableContent(next)) : createEditorHistory(getEditableContent(next))
    project(next)
    isDirty.value = fingerprint !== cleanContent
    fieldIssues.value = []
    return true
  }

  function updateDefinition(next: WorkflowDefinitionV2DTO): void { commitDocument(next) }

  function replaceDefinition(value: unknown): boolean {
    if (isSaving.value) return false
    if (!isV2Definition(value)) {
      fieldIssues.value = mapV2Issues([{ field: 'schema_version', message: 'JSON 解析失败或不是完整 v2 定义' }], definition.value)
      return false
    }
    const issue = documentStructureIssue(value)
    if (issue) { fieldIssues.value = mapV2Issues([issue], definition.value); return false }
    return commitDocument(definition.value ? { ...value, status: definition.value.status, version: definition.value.version } : value)
  }

  function applyGraph(nextNodes: V2GraphNode[], nextEdges: V2GraphEdge[]): void {
    if (isSaving.value || !definition.value || !baseline.value) return
    try {
      commitDocument(applyV2Graph(definition.value, nextNodes, nextEdges, baseline.value))
    } catch (error) {
      // Both inputs remain available while the conflict is repaired.
      nodes.value = nextNodes
      edges.value = nextEdges
      isDirty.value = true
      graphConflict.value = true
      fieldIssues.value = mapV2Issues([{ field: error instanceof Error && 'field' in error && typeof error.field === 'string' ? error.field : 'edges', message: '画布与文档的编辑发生冲突或缺少来源，请检查后重试' }], definition.value)
    }
  }

  function applySnippetPatch(patch: SnippetPatchDTO, anchor: { x: number; y: number }): void {
    if (!definition.value || isSaving.value || isLoading.value || isValidating.value || graphConflict.value) throw new Error('当前编辑状态不可应用片段，请重新预览。')
    if (!Number.isFinite(anchor.x) || !Number.isFinite(anchor.y)) throw new Error('片段布局位置无效。')
    const next = cloneWorkflow(definition.value)
    const isolated = cloneV2Value(patch)
    const keys = new Set(next.nodes.map(node => node.key))
    for (const node of isolated.nodes) {
      if (keys.has(node.key) || node.key === 'END') throw new Error('片段预览已失效，请重新准备。')
      keys.add(node.key)
    }
    if (!isolated.nodes.length) throw new Error('片段没有节点。')
    next.nodes.push(...isolated.nodes)
    next.edges.push(...isolated.edges)
    // Existing projection owns fallback positions. Fill each missing axis from it.
    const fallback = definitionToV2Graph(next)
    const positions = isolated.nodes.map(node => {
      const position = fallback.nodes.find(item => item.id === node.key)!.position
      const record = Object.hasOwn(isolated.layout, node.key) ? isolated.layout[node.key] : {}
      return { key: node.key, record, x: record.x === undefined ? position.x : record.x, y: record.y === undefined ? position.y : record.y }
    })
    if (positions.some(position => typeof position.x !== 'number' || typeof position.y !== 'number' || !Number.isFinite(position.x) || !Number.isFinite(position.y))) throw new Error('片段布局位置无效。')
    const minX = Math.min(...positions.map(position => position.x as number))
    const minY = Math.min(...positions.map(position => position.y as number))
    const layout = { ...(next.ui_layout.nodes ?? {}) }
    for (const position of positions) {
      const x = anchor.x + (position.x as number) - minX
      const y = anchor.y + (position.y as number) - minY
      if (!Number.isFinite(x) || !Number.isFinite(y)) throw new Error('片段布局位置超出范围。')
      layout[position.key] = { ...position.record, x, y }
    }
    next.ui_layout = { ...next.ui_layout, nodes: layout }
    if (documentStructureIssue(next) || !commitDocument(next)) throw new Error('片段结构无效，请重新准备。')
  }

  function updateNodes(value: V2GraphNode[]): void { applyGraph(value, edges.value) }
  function updateEdges(value: V2GraphEdge[]): void { applyGraph(nodes.value, value) }

  function updateNodeJson(oldKey: string, edited: WorkflowDefinitionV2DTO['nodes'][number]): boolean {
    if (isSaving.value || !definition.value || !isNode(edited)) return false
    if (edited.key !== oldKey) {
      fieldIssues.value = mapV2Issues([{ field: 'nodes', message: '节点 key 是系统生成的稳定标识，不可修改' }], definition.value)
      return false
    }
    if (!definition.value.nodes.some(node => node.key === oldKey)) return false
    return commitDocument({ ...definition.value, nodes: definition.value.nodes.map(node => node.key === oldKey ? cloneV2Value(edited) : node) })
  }

  async function preflight(): Promise<boolean> {
    if (!definition.value || isSaving.value || isLoading.value || isValidating.value || graphConflict.value) return false
    invalidateCatalog()
    const startedRevision = requestRevision
    const sequence = ++validationSequence
    const submitted = cloneWorkflow(definition.value)
    isValidating.value = true
    fieldIssues.value = []
    try {
      const preview = await validateWorkflow({ definition: submitted })
      if (requestRevision !== startedRevision || sequence !== validationSequence) return false
      catalog.value = preview.catalog
      previewDefinition.value = cloneWorkflow(preview.definition)
      previewWarnings.value = preview.warnings
      return true
    } catch (error) {
      if (requestRevision === startedRevision && sequence === validationSequence) fieldIssues.value = issuesFromV2Error(error, definition.value)
      return false
    } finally { if (sequence === validationSequence) isValidating.value = false }
  }

  async function loadCatalog(): Promise<boolean> {
    if (!definition.value || isDirty.value || isSaving.value || isLoading.value || isValidating.value
      || savedDefinition !== savedStamp(definition.value)) return false
    invalidateCatalog()
    const startedRevision = requestRevision
    const sequence = ++validationSequence
    isValidating.value = true
    try {
      const result = await getWorkflowCatalog(definition.value.workflow_id)
      if (requestRevision !== startedRevision || sequence !== validationSequence) return false
      catalog.value = result
      return true
    } catch (error) {
      if (requestRevision === startedRevision && sequence === validationSequence) fieldIssues.value = issuesFromV2Error(error, definition.value)
      return false
    } finally { if (sequence === validationSequence) isValidating.value = false }
  }

  async function save(): Promise<boolean> {
    if (isSaving.value || isValidating.value || isLoading.value || publicationRefreshRequired.value) return false
    invalidateCatalog()
    if (!definition.value || graphConflict.value) {
      if (graphConflict.value) return false
      fieldIssues.value = mapV2Issues([{ field: 'schema_version', message: '工作流不是可编辑的 v2 定义，或解析失败' }], null)
      return false
    }
    if (!definition.value.workflow_id) {
      fieldIssues.value = mapV2Issues([{ field: 'workflow_id', message: '请填写工作流 ID' }], definition.value)
      return false
    }
    isSaving.value = true
    fieldIssues.value = []
    const submitted = cloneWorkflow(definition.value)
    try {
      await validateWorkflow({ definition: submitted })
      const saved = await saveWorkflow(submitted.workflow_id, submitted)
      if (!isV2Definition(saved)) throw new Error('invalid_saved_definition')
      installCanonical(saved)
      savedDefinition = savedStamp(saved)
      cleanContent = editableFingerprint(getEditableContent(saved))
      isDirty.value = false
      notifySuccess('保存成功')
      return true
    } catch (error) {
      fieldIssues.value = issuesFromV2Error(error, definition.value)
      isDirty.value = definition.value !== null && editableFingerprint(getEditableContent(definition.value)) !== cleanContent
      return false
    } finally {
      isSaving.value = false
    }
  }

  function installCanonical(saved: WorkflowDefinitionV2DTO): void {
    rememberSavedMeta(saved)
    const content = getEditableContent(saved)
    history.value = history.value ? replaceEditorHistoryPresent(history.value, content) : createEditorHistory(content)
    project(saved)
    cleanContent = editableFingerprint(content)
    savedDefinition = savedStamp(saved)
    isDirty.value = false
  }
  const historyLocked = computed(() => isSaving.value || isLoading.value || isValidating.value || graphConflict.value || publicationRefreshRequired.value)
  const canUndo = computed(() => !historyLocked.value && !!history.value?.past.length)
  const canRedo = computed(() => !historyLocked.value && !!history.value?.future.length)
  function restoreHistory(direction: 'undo' | 'redo'): boolean {
    if (!definition.value || !history.value || !(direction === 'undo' ? canUndo.value : canRedo.value)) return false
    history.value = direction === 'undo' ? undoEditorHistory(history.value) : redoEditorHistory(history.value)
    project(assembleEditorDocument(definition.value, history.value.present))
    isDirty.value = editableFingerprint(history.value.present) !== cleanContent
    fieldIssues.value = []
    return true
  }
  function undo(): boolean { return restoreHistory('undo') }
  function redo(): boolean { return restoreHistory('redo') }
  async function refreshPublished(): Promise<boolean> {
    if (!definition.value || isSaving.value || isLoading.value) return false
    const context = loadRevision
    const submittedId = definition.value.workflow_id
    isSaving.value = true
    publicationRefreshRequired.value = true
    try {
      const saved = await getWorkflow(submittedId, 'json')
      if (loadRevision !== context || !isV2Definition(saved) || saved.workflow_id !== submittedId || saved.kind !== definition.value.kind) throw new Error('invalid_publication_refresh')
      installCanonical(saved)
      publicationRefreshRequired.value = false
      fieldIssues.value = []
      return true
    } catch (error) {
      if (context === loadRevision) fieldIssues.value = issuesFromV2Error(error, definition.value)
      return false
    } finally { if (context === loadRevision) isSaving.value = false }
  }

  return { savedMeta: readonly(savedMeta), canUndo, canRedo, undo, redo, refreshPublished, publicationRefreshRequired, revision, commitDocument, catalog, previewDefinition, previewWarnings, isValidating, invalidateCatalog, preflight, loadCatalog, definition, nodes, edges, baseline, selectedNodeId, selectedNode, isDirty, isLoading,
    isSaving, fieldIssues, graphConflict, canSave, startNew, load, save, updateDefinition, replaceDefinition,
    updateNodes, updateEdges, updateNodeJson, applySnippetPatch }
}
