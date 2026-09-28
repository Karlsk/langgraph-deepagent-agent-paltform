import { computed, ref, shallowRef } from 'vue'
import { getWorkflow, saveWorkflow, validateWorkflow } from '@/api/workflow'
import { notifySuccess } from '@/utils/notify'
import { applyV2Graph, definitionToV2Graph, type V2GraphEdge, type V2GraphNode } from '@/workflow/v2Graph'
import { cloneWorkflow, createBlankWorkflow, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { renameNodeKey } from '@/workflow/v2Refs'
import { issuesFromV2Error, mapV2Issues, type LocatedV2Issue } from '@/workflow/v2Issues'

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function isV2Definition(value: unknown): value is WorkflowDefinitionV2DTO {
  if (!isRecord(value)) return false
  const item = value as Partial<WorkflowDefinitionV2DTO>
  return item.schema_version === '2' && typeof item.workflow_id === 'string'
    && (item.kind === 'task' || item.kind === 'chat') && typeof item.name === 'string'
    && typeof item.description === 'string' && (item.status === 'draft' || item.status === 'published')
    && typeof item.version === 'number' && typeof item.entry_point === 'string'
    && Array.isArray(item.inputs) && Array.isArray(item.outputs) && Array.isArray(item.nodes)
    && Array.isArray(item.edges) && isRecord(item.features) && isRecord(item.ui_layout)
    && isRecord(item.config) && isRecord(item.secrets) && isRecord(item.state)
    && typeof item.max_cycles === 'number'
    && item.nodes.every((node) => isRecord(node) && typeof node.key === 'string'
      && typeof node.type === 'string' && typeof node.name === 'string'
      && isRecord(node.inputs) && isRecord(node.config) && Array.isArray(node.outputs)
      && typeof node.is_answer === 'boolean')
    && item.edges.every((edge) => isRecord(edge) && typeof edge.source === 'string'
      && typeof edge.target === 'string' && (edge.condition === null || isRecord(edge.condition))
      && (edge.label === null || typeof edge.label === 'string'))
}

export function useWorkflowDesignerV2() {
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
  let revision = 0
  const canSave = computed(() => definition.value !== null && !isLoading.value && !graphConflict.value)
  const selectedNode = computed(() => nodes.value.find((node) => node.id === selectedNodeId.value) ?? null)

  function project(next: WorkflowDefinitionV2DTO): void {
    const graph = definitionToV2Graph(next)
    definition.value = cloneWorkflow(next)
    nodes.value = graph.nodes
    edges.value = graph.edges
    baseline.value = graph.baseline
    graphConflict.value = false
  }

  function startNew(): void {
    project(createBlankWorkflow('', 'task'))
    isDirty.value = false
    fieldIssues.value = []
  }

  async function load(workflowId: string): Promise<void> {
    isLoading.value = true
    fieldIssues.value = []
    try {
      const result = await getWorkflow(workflowId, 'json')
      if (!isV2Definition(result)) throw new Error('invalid_v2_definition')
      project(result)
      isDirty.value = false
    } catch {
      definition.value = null
      nodes.value = []
      edges.value = []
      baseline.value = null
      fieldIssues.value = mapV2Issues([{ field: 'schema_version', message: '工作流不是可编辑的 v2 定义，或解析失败' }], null)
    } finally {
      isLoading.value = false
    }
  }

  function updateDefinition(next: WorkflowDefinitionV2DTO): void {
    definition.value = cloneWorkflow(next)
    revision++
    isDirty.value = true
    if (!graphConflict.value) fieldIssues.value = []
  }

  function replaceDefinition(value: unknown): void {
    if (!isV2Definition(value)) {
      fieldIssues.value = mapV2Issues([{ field: 'schema_version', message: 'JSON 解析失败或不是完整 v2 定义' }], definition.value)
      return
    }
    project(definition.value
      ? { ...value, status: definition.value.status, version: definition.value.version }
      : value)
    isDirty.value = true
    revision++
    fieldIssues.value = []
  }

  function applyGraph(nextNodes: V2GraphNode[], nextEdges: V2GraphEdge[]): void {
    if (!definition.value || !baseline.value) return
    try {
      const next = applyV2Graph(definition.value, nextNodes, nextEdges, baseline.value)
      project(next)
      revision++
      isDirty.value = true
      fieldIssues.value = []
    } catch {
      // Retain the user's canvas changes and the document for manual resolution.
      nodes.value = nextNodes
      edges.value = nextEdges
      isDirty.value = true
      graphConflict.value = true
      revision++
      fieldIssues.value = mapV2Issues([{ field: 'edges', message: '画布与文档的编辑发生冲突或缺少来源，请检查后重试' }], definition.value)
    }
  }

  function updateNodes(value: V2GraphNode[]): void { applyGraph(value, edges.value) }
  function updateEdges(value: V2GraphEdge[]): void { applyGraph(nodes.value, value) }

  function renameNode(oldKey: string, newKey: string): boolean {
    if (!definition.value) return false
    try {
      const renamed = renameNodeKey(definition.value, oldKey, newKey)
      project(renamed)
      revision++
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
    if (!definition.value || !edited || typeof edited.key !== 'string') return false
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
      revision++
      selectedNodeId.value = edited.key
      isDirty.value = true
      fieldIssues.value = []
      return true
    } catch {
      fieldIssues.value = mapV2Issues([{ field: 'nodes', message: '节点 key 无效或引用无法安全改写' }], definition.value)
      return false
    }
  }

  async function save(): Promise<boolean> {
    if (isSaving.value) return false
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
    const submittedRevision = revision
    try {
      await validateWorkflow(submitted)
      const saved = await saveWorkflow(submitted.workflow_id, submitted)
      if (!isV2Definition(saved)) throw new Error('invalid_saved_definition')
      if (revision === submittedRevision) {
        project(saved)
        isDirty.value = false
      } else if (definition.value) {
        definition.value = { ...definition.value, status: saved.status, version: saved.version }
        isDirty.value = true
      }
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

  return { definition, nodes, edges, baseline, selectedNodeId, selectedNode, isDirty, isLoading,
    isSaving, fieldIssues, canSave, startNew, load, save, updateDefinition, replaceDefinition,
    updateNodes, updateEdges, renameNode, updateNodeJson }
}
