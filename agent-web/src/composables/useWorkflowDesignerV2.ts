import { computed, ref, shallowRef } from 'vue'
import { getWorkflow, getWorkflowCatalog, saveWorkflow, validateWorkflow } from '@/api/workflow'
import { notifySuccess } from '@/utils/notify'
import { applyV2Graph, definitionToV2Graph, type V2GraphEdge, type V2GraphNode } from '@/workflow/v2Graph'
import type { SnippetPatchDTO } from '@/workflow/v2Snippet'
import { cloneV2Value, cloneWorkflow, createBlankWorkflow, type VariableCatalogDTO, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { renameNodeKey } from '@/workflow/v2Refs'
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
  const catalog = shallowRef<VariableCatalogDTO | null>(null)
  const previewDefinition = shallowRef<WorkflowDefinitionV2DTO | null>(null)
  const previewWarnings = shallowRef<unknown[]>([])
  const isValidating = ref(false)
  let revision = 0
  let loadRevision = 0
  let savedDefinition: string | null = null
  function invalidateCatalog(): void {
    revision++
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
  const canSave = computed(() => definition.value !== null && !isLoading.value && !isSaving.value && !isValidating.value && !graphConflict.value)
  const selectedNode = computed(() => nodes.value.find((node) => node.id === selectedNodeId.value) ?? null)

  function project(next: WorkflowDefinitionV2DTO): void {
    invalidateCatalog()
    const graph = definitionToV2Graph(next)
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
    isLoading.value = false
    selectedNodeId.value = null
    savedDefinition = null
    const blank = createBlankWorkflow(init?.workflowId ?? '', init?.kind ?? 'task')
    if (init?.name) blank.name = init.name
    if (init?.description) blank.description = init.description
    project(blank)
    isDirty.value = false
    fieldIssues.value = []
  }

  async function load(workflowId: string, clearBeforeLoad = false): Promise<void> {
    if (isSaving.value) return
    const currentLoad = ++loadRevision
    invalidateCatalog()
    savedDefinition = null
    isLoading.value = true
    if (clearBeforeLoad) {
      definition.value = null
      nodes.value = []
      edges.value = []
      baseline.value = null
      selectedNodeId.value = null
      isDirty.value = false
    }
    fieldIssues.value = []
    try {
      const result = await getWorkflow(workflowId, 'json')
      if (currentLoad !== loadRevision) return
      if (!isV2Definition(result)) throw new Error('invalid_v2_definition')
      project(result)
      savedDefinition = JSON.stringify(result)
      isDirty.value = false
    } catch {
      if (currentLoad !== loadRevision) return
      definition.value = null
      nodes.value = []
      edges.value = []
      baseline.value = null
      fieldIssues.value = mapV2Issues([{ field: 'schema_version', message: '工作流不是可编辑的 v2 定义，或解析失败' }], null)
    } finally {
      if (currentLoad === loadRevision) isLoading.value = false
    }
  }

  function updateDefinition(next: WorkflowDefinitionV2DTO): void {
    if (isSaving.value) return
    invalidateCatalog()
    definition.value = cloneWorkflow(next)
    isDirty.value = true
    if (!graphConflict.value) fieldIssues.value = []
  }

  function replaceDefinition(value: unknown): void {
    if (isSaving.value) return
    invalidateCatalog()
    if (!isV2Definition(value)) {
      fieldIssues.value = mapV2Issues([{ field: 'schema_version', message: 'JSON 解析失败或不是完整 v2 定义' }], definition.value)
      return
    }
    project(definition.value
      ? { ...value, status: definition.value.status, version: definition.value.version }
      : value)
    isDirty.value = true
    fieldIssues.value = []
  }

  function applyGraph(nextNodes: V2GraphNode[], nextEdges: V2GraphEdge[]): void {
    if (isSaving.value || !definition.value || !baseline.value) return
    invalidateCatalog()
    try {
      const next = applyV2Graph(definition.value, nextNodes, nextEdges, baseline.value)
      project(next)
      isDirty.value = true
      fieldIssues.value = []
    } catch {
      // Retain the user's canvas changes and the document for manual resolution.
      nodes.value = nextNodes
      edges.value = nextEdges
      isDirty.value = true
      graphConflict.value = true
      fieldIssues.value = mapV2Issues([{ field: 'edges', message: '画布与文档的编辑发生冲突或缺少来源，请检查后重试' }], definition.value)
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
    const graph = definitionToV2Graph(next)
    const document = cloneWorkflow(next)
    // All fallible construction is complete before mutating any editor state.
    invalidateCatalog()
    definition.value = document
    nodes.value = graph.nodes
    edges.value = graph.edges
    baseline.value = graph.baseline
    isDirty.value = true
  }

  function updateNodes(value: V2GraphNode[]): void { applyGraph(value, edges.value) }
  function updateEdges(value: V2GraphEdge[]): void { applyGraph(nodes.value, value) }

  function renameNode(oldKey: string, newKey: string): boolean {
    if (isSaving.value || !definition.value) return false
    try {
      const renamed = renameNodeKey(definition.value, oldKey, newKey)
      project(renamed)
      selectedNodeId.value = newKey
      isDirty.value = true
      fieldIssues.value = []
      return true
    } catch {
      fieldIssues.value = mapV2Issues([{ field: 'nodes', message: '节点 key 无效或引用无法安全改写' }], definition.value)
      return false
    }
  }

  function updateNodeJson(oldKey: string, edited: WorkflowDefinitionV2DTO['nodes'][number]): boolean {
    if (isSaving.value || !definition.value || !isNode(edited)) return false
    if (edited.key === oldKey) {
      updateNodes(nodes.value.map((node) => node.id === oldKey
        ? { ...node, data: { ...node.data, node: edited } } : node))
      return !graphConflict.value
    }
    try {
      const beforeRename = cloneWorkflow(definition.value)
      const index = beforeRename.nodes.findIndex((node) => node.key === oldKey)
      if (index < 0) return false
      beforeRename.nodes[index] = { ...edited, key: oldKey }
      const renamed = renameNodeKey(beforeRename, oldKey, edited.key)
      project(renamed)
      selectedNodeId.value = edited.key
      isDirty.value = true
      fieldIssues.value = []
      return true
    } catch {
      fieldIssues.value = mapV2Issues([{ field: 'nodes', message: '节点 key 无效或引用无法安全改写' }], definition.value)
      return false
    }
  }

  async function preflight(): Promise<boolean> {
    if (!definition.value || isSaving.value || isLoading.value || isValidating.value || graphConflict.value) return false
    invalidateCatalog()
    const startedRevision = revision
    const submitted = cloneWorkflow(definition.value)
    isValidating.value = true
    fieldIssues.value = []
    try {
      const preview = await validateWorkflow(submitted)
      if (revision !== startedRevision) return false
      catalog.value = preview.catalog
      previewDefinition.value = cloneWorkflow(preview.definition)
      previewWarnings.value = preview.warnings
      return true
    } catch (error) {
      if (revision === startedRevision) fieldIssues.value = issuesFromV2Error(error, definition.value)
      return false
    } finally { isValidating.value = false }
  }

  async function loadCatalog(): Promise<boolean> {
    if (!definition.value || isDirty.value || isSaving.value || isLoading.value || isValidating.value
      || savedDefinition !== JSON.stringify(definition.value)) return false
    invalidateCatalog()
    const startedRevision = revision
    isValidating.value = true
    try {
      const result = await getWorkflowCatalog(definition.value.workflow_id)
      if (revision !== startedRevision) return false
      catalog.value = result
      return true
    } catch (error) {
      if (revision === startedRevision) fieldIssues.value = issuesFromV2Error(error, definition.value)
      return false
    } finally { isValidating.value = false }
  }

  async function save(): Promise<boolean> {
    if (isSaving.value || isValidating.value) return false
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
      await validateWorkflow(submitted)
      const saved = await saveWorkflow(submitted.workflow_id, submitted)
      if (!isV2Definition(saved)) throw new Error('invalid_saved_definition')
      project(saved)
      savedDefinition = JSON.stringify(saved)
      isDirty.value = false
      notifySuccess('保存成功')
      return true
    } catch (error) {
      fieldIssues.value = issuesFromV2Error(error, definition.value)
      isDirty.value = true
      return false
    } finally {
      isSaving.value = false
    }
  }

  return { catalog, previewDefinition, previewWarnings, isValidating, invalidateCatalog, preflight, loadCatalog, definition, nodes, edges, baseline, selectedNodeId, selectedNode, isDirty, isLoading,
    isSaving, fieldIssues, graphConflict, canSave, startNew, load, save, updateDefinition, replaceDefinition,
    updateNodes, updateEdges, renameNode, updateNodeJson, applySnippetPatch }
}
