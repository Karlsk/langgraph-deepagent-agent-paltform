<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, provide, ref, shallowRef, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useWorkflowIdentitySource, type WorkflowAppIdentity } from '@/composables/useWorkflowAppIdentity'
import { useConfirm } from '@/composables/useConfirm'
import { useWorkflowEditorShortcuts } from '@/composables/useWorkflowEditorShortcuts'
import { hasVisibleWorkflowDialog } from '@/workflow/editorFocus'
import { useWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import { draftWithin, type DraftOwner } from '@/workflow/fieldDrafts'
import { planNodeDeletion } from '@/workflow/v2Deletion'
import { useWorkflowSnippet } from '@/composables/useWorkflowSnippet'
import WorkflowSnippetDialog from './WorkflowSnippetDialog.vue'
import { useWorkflowDesignerV2 } from '@/composables/useWorkflowDesignerV2'
import { useWorkflowCapabilities } from '@/composables/useWorkflowCapabilities'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import WorkflowWorkspace from './WorkflowWorkspace.vue'
import WorkflowAdvancedJsonDialog from './WorkflowAdvancedJsonDialog.vue'
import NodeAdvancedJsonDialog from './NodeAdvancedJsonDialog.vue'
import { instanceKey, sameInstance, verifiedCanvasKey, type RunInstanceKey } from '@/workflow/runIdentity'
import type { CanvasExecution } from '@/workflow/v2RunOverlay'
import WorkflowRunOverlay from './canvas/WorkflowRunOverlay.vue'
import WorkflowActionsV2 from './WorkflowActionsV2.vue'
import WorkflowMetaPanelV2 from '@/views/workflow/panel/WorkflowMetaPanelV2.vue'
import NodeConfigPanel from '@/views/workflow/panel/NodeConfigPanel.vue'
import NodeDebugPanel from '@/views/workflow/panel/NodeDebugPanel.vue'
import TaskRunPanel from './panel/TaskRunPanel.vue'
import VariableInspector from './panel/VariableInspector.vue'
import VersionSummaryPanel from './panel/VersionSummaryPanel.vue'
import type { InspectionTarget } from '@/workflow/variableInspection'
import { useWorkflowRunAudit } from '@/composables/useWorkflowRunAudit'
import { useWorkflowTaskRun } from '@/composables/useWorkflowTaskRun'
import { useWorkflowInspector, type InspectorTarget } from '@/composables/useWorkflowInspector'
import WorkflowIoPanel from './panel/WorkflowIoPanel.vue'
import WorkflowSecretsDialog from './WorkflowSecretsDialog.vue'
import CanvasContextMenu from './canvas/CanvasContextMenu.vue'
import type { ContextMenuItem } from './canvas/CanvasContextMenu.vue'
import { CANVAS_NOTE_ACTIONS } from './canvas/noteActions'
import { moveLoopWithMembers, setLoopMembership } from '@/workflow/loopLayout'
import LoopMembershipDialog from './canvas/LoopMembershipDialog.vue'
import { reorderSourceBranches } from '@/workflow/branchEdits'
import BranchPanel from './canvas/BranchPanel.vue'
import NodeAddPreview from './canvas/NodeAddPreview.vue'
import NodePickerDialog from './canvas/NodePickerDialog.vue'
import DslPreviewDialog from './DslPreviewDialog.vue'
import DslImportDialog from './DslImportDialog.vue'
import ConditionEdgePanel from './canvas/ConditionEdgePanel.vue'
import { nextNodeDisplayName, nextNodeKey, type NodePickerPick } from './canvas/nodeCatalog'
import { type EdgeV2DTO, type NodeV2DTO, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { isCurrentV2Issue, type LocatedV2Issue } from '@/workflow/v2Issues'
import { nodeLabelOf } from '@/workflow/labels'
import { useNodeDescriptors, NODE_DESCRIPTORS_CONTEXT } from '@/composables/useNodeDescriptors'
import { createNodeDefaults } from '@/workflow/nodeDescriptors'
import {
  IO_ENTRY_EDGE_ID, IO_INPUT_NODE_ID, addComment, buildIoNodes, buildNoteNodes,
  canBeEntryPoint, edgesFromCanvas, ioIdOf, isIoNodeId, isNoteNodeId,
  loopBodyMembers, noteIdOf, realCanvasNodes, removeComment, updateComment, writeIoLayout,
} from '@/workflow/v2IoNodes'
import { addWorkflowNode, patchWorkflowNode } from '@/workflow/documentEdits'
import { applyV2Graph } from '@/workflow/v2Graph'
import { canConnectTaskNodes, mergeTaskOutputFields } from '@/workflow/taskOutputs'

const route = useRoute()
const router = useRouter()
const routeReady = ref(false)
let routeLoadGeneration = 0
const descriptorState = useNodeDescriptors()
provide(NODE_DESCRIPTORS_CONTEXT, descriptorState.collection)
const designer = useWorkflowDesignerV2()
const { definition, nodes, edges, selectedNodeId, isDirty, isSaving: saving, isLoading, fieldIssues, canSave,
  catalog, previewDefinition, previewWarnings, isValidating, preflight, loadCatalog, invalidateCatalog,
  startNew, load, save, replaceDefinition, updateDefinition, updateNodes, updateEdges, updateNodeJson } = designer
const documentIdentity = computed<WorkflowAppIdentity | null>(() => {
  const d = definition.value
  return d ? { workflowId: d.workflow_id || null, name: d.name, kind: d.kind, status: d.status, version: d.version } : null
})
const savedIdentity = shallowRef<WorkflowAppIdentity | null>(null)
const leavingIdentity = ref(false)
watch(() => route.fullPath, () => { leavingIdentity.value = false })
// Only retain the small display projection; the editor remains the document authority.
watch([documentIdentity, isDirty], ([identity, dirty]) => {
  if (!dirty) savedIdentity.value = identity
}, { immediate: true })
useWorkflowIdentitySource(computed(() => leavingIdentity.value ? savedIdentity.value : documentIdentity.value))
const taskController = useWorkflowTaskRun({
  workflowId: () => route.name === 'workflow-design' ? String(route.params.workflowId ?? '') : '',
  blocked: () => designer.publicationRefreshRequired.value || isDirty.value || isSaving.value || isValidating.value || edgeDraftBlocked.value || jsonInvalid.value || nodeJsonInvalid.value || metaInvalid.value || nodeFormInvalid.value,
})
const runAudit = useWorkflowRunAudit(()=>String(route.params.workflowId ?? ''),()=>taskController.rootRunId.value)
const liveRunId = taskController.rootRunId
const liveInstances = taskController.instances
const liveVersion = taskController.workflowVersion
const liveActive = taskController.loading
const instanceFilter = ref<string | null>(null)
watch(liveRunId,()=>{instanceFilter.value=null},{flush:'sync'})
const liveTree = computed(() => {
  if (!liveRunId.value || liveVersion.value === null || !taskController.definition.value) return []
  return [{run_id:liveRunId.value,workflow_id:taskController.definition.value.workflow_id,workflow_version:liveVersion.value,parent_run_id:null as string|null,parent_node_key:null as string|null,status:'running' as const},
    ...[...new Map(liveInstances.value.filter(i=>i.run_id!==liveRunId.value).map(i=>[i.run_id,{run_id:i.run_id,workflow_id:'',workflow_version:0,parent_run_id:i.parent_run_id,parent_node_key:i.parent_node_key,status:i.status}])).values()]]
})
const runInstances = computed(() => {
  const current=definition.value, source=taskController.definition.value, root=liveRunId.value
  const map=(i:CanvasExecution, rows:typeof liveTree.value, version:number|null):CanvasExecution=>({...i,canvas_key:current&&root?verifiedCanvasKey(i,source,version,current,root,rows):null})
  const auditVersion=runAudit.tree.value.find(r=>r.run_id===root)?.workflow_version ?? null
  return [...liveInstances.value.map(i=>map(i,liveTree.value,liveVersion.value)),...runAudit.instances.value.map(i=>map(i,runAudit.tree.value,auditVersion))]
})
const canvasExecutions = computed(()=>runInstances.value.filter(i=>i.canvas_key!==null))
const visibleRunInstances = computed(()=>instanceFilter.value===null?runInstances.value:runInstances.value.filter(i=>i.canvas_key===instanceFilter.value))
const selectedExecutionKey = computed(()=>runInstances.value.find(i=>sameInstance(instanceKey(i),runAudit.selectedInstance.value))?.canvas_key ?? null)
async function selectRunInstance(key:RunInstanceKey):Promise<void> {
  const current=routeLoadGeneration
  if(!await requestInspector({kind:'run'}) || current!==routeLoadGeneration)return
  const instance=runInstances.value.find(i=>sameInstance(instanceKey(i),key))
  if(!instance)return
  if(workspace.value?.exclusivePanels)bottomOpen.value=false
  runAudit.selectInstance(key)
  if(instance.canvas_key)canvas.value?.focusNode(instance.canvas_key,false)
}
async function openNodeExecutions(key:string):Promise<void> {
  const current=routeLoadGeneration
  if(!await requestInspector({kind:'run'}) || current!==routeLoadGeneration)return
  if(workspace.value?.exclusivePanels)bottomOpen.value=false
  instanceFilter.value=key
  const matches=runInstances.value.filter(i=>i.canvas_key===key)
  if(matches.length===1)await selectRunInstance(instanceKey(matches[0]!))
  else runAudit.selectInstance(null)
}
const nodeAdvancedJsonOpen = ref(false)
function restoreNodeAdvancedFocus(): void {
  void nextTick(() => {
    if (nodeAdvancedJsonOpen.value || hasVisibleWorkflowDialog()) return
    const target = rightOpen.value && inspectorTarget.value.kind === 'node'
      ? document.querySelector<HTMLElement>('[data-testid="node-advanced-json-button"]')
      : document.querySelector<HTMLElement>('.workspace-switches button')
    target?.focus()
  })
}
const advancedJsonOpen = ref(false)
const advancedMenu = ref<HTMLDetailsElement | null>(null)
let advancedOrigin: HTMLElement | null = null
function openAdvancedJson(event?: Event): void {
  const origin = event?.currentTarget instanceof HTMLElement ? event.currentTarget : null
  advancedOrigin = origin?.closest('details.designer-advanced')?.querySelector<HTMLElement>('summary') ?? origin
  advancedJsonOpen.value = true
}
function restoreAdvancedFocus(): void {
  void nextTick(() => {
    if (advancedJsonOpen.value || !advancedMenu.value) return
    const visible = advancedOrigin?.isConnected && !advancedOrigin.closest('[hidden], [inert], [aria-hidden="true"]') && getComputedStyle(advancedOrigin).display !== 'none'
    const target = visible ? advancedOrigin : advancedMenu.value.querySelector<HTMLElement>('summary')
    target?.focus()
  })
}
const lastSaveFailed = ref(false)
const issuesExpanded = ref(false)
const topologyTarget = ref<HTMLElement | null>(null)
const inspector = useWorkflowInspector(beforeInspectorChange)
const rightOpen = inspector.visible
const inspectorTarget = inspector.target
const rightTitle = computed(() => inspectorTarget.value.kind === 'node' ? `节点 · ${nodeLabelOf(definition.value, selectedNodeId.value ?? '')}` : inspectorTarget.value.kind === 'edge' ? '条件边设置' : inspectorTarget.value.kind === 'properties' ? '工作流属性' : inspectorTarget.value.kind === 'input' ? '输入设置' : inspectorTarget.value.kind === 'output' ? '返回结果 / Answer' : inspectorTarget.value.kind === 'run' ? '运行输入与结果' : inspectorTarget.value.kind === 'versions' ? '版本摘要' : '图结构与问题')
const inspectorDecision = shallowRef<{ resolve: (allowed: boolean) => void; owner: string | null; kind: 'node' | 'edge' | 'properties' | 'input' | 'output'; origin: HTMLElement | null } | null>(null)
const retainedNodeDraft = ref<string | null>(null)
watch(inspectorDecision, async pending => {
  if (!pending) return
  await nextTick()
  if (inspectorDecision.value !== pending) return
  const target = document.querySelector<HTMLElement>('[data-testid="inspector-continue"]')
  target?.focus()
  target?.scrollIntoView?.({ block: 'nearest' })
})
function finishInspectorDecision(allowed: boolean): void {
  const pending = inspectorDecision.value
  const restore = !allowed && document.activeElement?.closest('[data-testid="inspector-draft-decision"]')
  inspectorDecision.value = null
  pending?.resolve(allowed)
  if (restore) void nextTick(() => {
    const origin = pending?.origin
    if (inspectorDecision.value || hasVisibleWorkflowDialog() || !origin?.isConnected || origin.closest('[inert], [hidden], [aria-hidden="true"]')) return
    for (let element: HTMLElement | null = origin; element; element = element.parentElement) {
      const style = getComputedStyle(element)
      if (style.display === 'none' || style.visibility === 'hidden') return
    }
    origin.focus()
  })
}

async function beforeInspectorChange(from: InspectorTarget, to: InspectorTarget | null): Promise<boolean> {
  finishInspectorDecision(false)
  let blocked = false
  if (from.kind === 'node') blocked = nodeConfigCloseBlocked.value && retainedNodeDraft.value !== from.key
  else if (from.kind === 'edge') blocked = to !== null && edgeDraftBlocked.value
  else if (from.kind === 'properties') blocked = !!metaErrors.value.workflow
  else if (from.kind === 'input' || from.kind === 'output') blocked = !!metaErrors.value.io
  if (!blocked || from.kind === 'structure' || from.kind === 'run' || from.kind === 'versions') return true
  const kind = from.kind
  // A retained edge may be hidden: reveal its owner before awaiting a decision.
  rightOpen.value = true
  if (workspace.value?.exclusivePanels) bottomOpen.value = false
  return new Promise<boolean>(resolve => { inspectorDecision.value = { resolve, owner: from.kind === 'node' ? from.key : null, kind, origin: document.activeElement instanceof HTMLElement ? document.activeElement : null } })
}
async function applyEdgeDraft(): Promise<boolean> {
  const captured = edgePanel.value?.captureDraft()
  if (!captured || !onEdgeConfirm(captured.patch, captured.revision)) return false
  await nextTick()
  edgePanel.value?.discardDraft()
  return true
}
async function applyInspectorDecision(): Promise<void> {
  const pending = inspectorDecision.value
  if (pending?.kind === 'edge' && await applyEdgeDraft() && inspectorDecision.value === pending) finishInspectorDecision(true)
}
function discardInspectorDraft(): void {
  const pending = inspectorDecision.value
  if (!pending) return
  if (pending.kind === 'node') { void discardNodeDraft(); return }
  if (pending.kind === 'edge') edgePanel.value?.discardDraft()
  else if (pending.kind === 'properties') metaPanel.value?.discardDraft()
  else ioPanel.value?.discardDraft()
  finishInspectorDecision(true)
}
async function openIo(slot: 'input' | 'output'): Promise<void> {
  if (await requestInspector({ kind: slot })) ioSlot.value = slot
}

function requestInspector(next: InspectorTarget | null): Promise<boolean> {
  if (composingInput.value) return Promise.resolve(false)
  commitPendingSourceInputs()
  finishInspectorDecision(false)
  return inspector.request(next)
}
const workspace = ref<InstanceType<typeof WorkflowWorkspace> | null>(null)
async function requestRightOpen(open: boolean): Promise<void> {
  const restoreBottom = !open && !!workspace.value?.exclusivePanels && bottomOpen.value
  if (restoreBottom) bottomOpen.value = false
  if (await requestInspector(open ? inspectorTarget.value : null)) {
    if (open && workspace.value?.exclusivePanels) bottomOpen.value = false
    else if (restoreBottom) bottomOpen.value = true
  }
}
async function requestBottomOpen(open: boolean): Promise<void> {
  const routeGeneration = routeLoadGeneration
  if (open && rightOpen.value && workspace.value?.exclusivePanels && !await requestInspector(null)) return
  if (routeGeneration === routeLoadGeneration) bottomOpen.value = open
}
function keepInspectorDraft(): void {
  if (legacyFormInvalid.value) return
  retainedNodeDraft.value = selectedNodeId.value
  finishInspectorDecision(true)
}
async function openTask(): Promise<void> {
  const current = routeLoadGeneration
  if (!await requestInspector({ kind: 'run' }) || current !== routeLoadGeneration) return
  if (workspace.value?.exclusivePanels) bottomOpen.value = false
  await taskController.open()
}
const versionSummary = ref<InstanceType<typeof VersionSummaryPanel>>()
watch([() => definition.value?.workflow_id, () => definition.value?.kind], (_next, previous) => {
  if (previous && inspectorTarget.value.kind === 'versions') void requestInspector(null)
}, { flush: 'sync' })
async function onWorkflowPublished(): Promise<void> {
  const previousVersion = designer.savedMeta.value?.version, current = routeLoadGeneration, id = definition.value?.workflow_id
  if (!await designer.refreshPublished()) return
  await nextTick()
  if (current !== routeLoadGeneration || definition.value?.workflow_id !== id) return
  if (designer.savedMeta.value?.version === previousVersion && inspectorTarget.value.kind === 'versions' && rightOpen.value && versionSummary.value?.hasLoaded) await versionSummary.value.refresh()
}
async function openVersions(): Promise<void> {
  if (rightOpen.value && inspectorTarget.value.kind === 'versions') { await requestInspector(null); return }
  if (await requestInspector({ kind: 'versions' }) && workspace.value?.exclusivePanels) bottomOpen.value = false
}
function showStructure(): void { void requestInspector({ kind: 'structure' }) }

const bottomOpen = ref(false)
const bottomView = ref<'declarations' | 'values' | 'instances'>('declarations')
const inspectionTarget = computed<InspectionTarget | null>(() => {
  const root = liveRunId.value, runId = runAudit.selectedRunId.value ?? root
  if (!root || !runId) return null
  const workflowId = runAudit.tree.value.find(row => row.run_id === runId)?.workflow_id
    ?? runAudit.detailsByRun.value[runId]?.workflow_id ?? (runId === root ? taskController.definition.value?.workflow_id : '') ?? ''
  return { workflowId, rootRunId: root, runId, instance: runAudit.selectedInstance.value }
})
watch(liveRunId, () => { bottomView.value = 'declarations' }, { flush: 'sync' })
function closeAdvancedMenu(event: Event): void {
  if (!(event.target instanceof Element)) return
  const menu = event.target.closest('details.designer-advanced')
  if (!(menu instanceof HTMLDetailsElement)) return
  if (event instanceof KeyboardEvent) {
    if (event.isComposing || event.key !== 'Escape' || event.defaultPrevented) return
    menu.open = false; menu.querySelector<HTMLElement>('summary')?.focus(); event.preventDefault(); event.stopPropagation()
  } else if (event.target.closest('button:not([disabled])')) {
    menu.open = false; menu.querySelector<HTMLElement>('summary')?.focus()
  }
}
const actionsBusy = ref(false)
const isSaving = computed(() => saving.value || isLoading.value || actionsBusy.value)
const { canEdit, refresh: refreshCapabilities } = useWorkflowCapabilities()
const isNewMode = computed(() => route.name === 'workflow-new-design')
/** 创建弹窗经 query 传入初始文档字段；缺省时保持无参 startNew() 的旧行为。 */
function newInitFromQuery(): { workflowId?: string; kind?: 'chat' | 'task'; name?: string; description?: string } | undefined {
  const text = (value: unknown): string => (typeof value === 'string' ? value.trim() : '')
  const workflowId = text(route.query.workflowId)
  const name = text(route.query.name)
  const description = text(route.query.description)
  if (!workflowId && !name && !description) return undefined
  return { workflowId, kind: route.query.kind === 'chat' ? 'chat' : 'task', name, description }
}
const jsonText = ref('')
const jsonInvalid = ref(false)
const nodeJsonInvalid = ref(false)
const metaInvalid = ref(false)
const outputSemanticInvalid = ref(false)
const contractRefreshRevision = ref(0)
const fieldDrafts = useWorkflowFieldDrafts()
const legacyFormInvalid = ref(false)
const nodeFormInvalid = computed(() => legacyFormInvalid.value || fieldDrafts.blockingReasons.value.length > 0)
const activeFormInvalid = computed(() => legacyFormInvalid.value || fieldDrafts.blockingReasons.value.some(item => item.owner.nodeKey === selectedNodeId.value && item.owner.fieldPath[0] !== '$node-json'))
const hasBlockingDraft = computed(() => isDirty.value || jsonInvalid.value || nodeJsonInvalid.value || metaInvalid.value || nodeFormInvalid.value || edgeDraftBlocked.value)
const saveState = computed(() => {
  if (isLoading.value) return '加载中…'
  if (saving.value) return '保存中…'
  if (actionsBusy.value) return '发布中…'
  if (lastSaveFailed.value) return hasBlockingDraft.value ? '保存失败 · 有未保存修改' : '保存失败'
  if (hasBlockingDraft.value) return '有未保存修改'
  return isNewMode.value ? '尚未创建' : '已保存'
})
const edgePanel = ref<InstanceType<typeof ConditionEdgePanel> | null>(null)
const edgeDraftBlocked = computed(() => !!edgePanel.value?.pending)
function reorderBranches(payload: { source: string; orderedIndexes: number[]; revision: number }): void {
  if (!definition.value || topologyReadonly.value || edgeDraftBlocked.value || payload.revision !== designer.revision.value) return
  try { if (designer.commitDocument(reorderSourceBranches(definition.value, payload.source, payload.orderedIndexes))) selectedEdgeId.value = null }
  catch { ElMessage.warning('分支声明已变化，请重新选择。') }
}
function editBranch(payload: { index: number; revision: number }): void {
  if (payload.revision === designer.revision.value && definition.value?.edges[payload.index]) onSelectEdge(`v2-edge-${payload.index}`)
}
function removeBranch(payload: { index: number; revision: number }): void {
  if (!definition.value || topologyReadonly.value || edgeDraftBlocked.value || payload.revision !== designer.revision.value || !definition.value.edges[payload.index]) return
  if (designer.commitDocument({ ...definition.value, edges: definition.value.edges.filter((_, index) => index !== payload.index) })) selectedEdgeId.value = null
}
const topologyReadonly = computed(() => designer.publicationRefreshRequired.value || !canEdit.value || !definition.value || isSaving.value || nodeFormInvalid.value || nodeJsonInvalid.value || jsonInvalid.value || metaInvalid.value)
/** 拓扑被冻结的具体原因；菜单 hint 与提示条共用，替代「存在未提交的草稿修改」这类静态文案。 */
const draftBlockers = computed<string[]>(() => {
  const blockers: string[] = []
  if (designer.publicationRefreshRequired.value) blockers.push('发布状态待刷新')
  if (!canEdit.value) blockers.push('当前角色只读')
  if (isSaving.value) blockers.push('正在保存')
  if (jsonInvalid.value) blockers.push('工作流 JSON 有语法错误')
  if (nodeJsonInvalid.value) blockers.push('节点 JSON 结构无效')
  if (legacyFormInvalid.value) blockers.push('节点表单有未提交的无效草稿')
  for (const item of fieldDrafts.blockingReasons.value) blockers.push(`${item.owner.nodeKey}/${item.owner.fieldPath.join('/')}: ${item.error}`)
  if (metaInvalid.value) blockers.push('属性 / 输入输出有未提交的修改')
  if (edgeDraftBlocked.value) blockers.push('条件边有未应用修改')
  return blockers
})
const draftBlockersText = computed(() => draftBlockers.value.join('；'))
const pendingSourceInputs = shallowRef(new Set<Element>())
let sourceInputTarget: Element | null = null
watch(fieldDrafts.blockingReasons, blockers => {
  pendingSourceInputs.value = new Set([...pendingSourceInputs.value].filter(element => {
    const encoded = element.closest('[data-workflow-field-owner]')?.getAttribute('data-workflow-field-owner')
    if (!encoded) return true
    const owner = JSON.parse(encoded) as DraftOwner
    return blockers.some(item => draftWithin(owner, item.owner))
  }))
}, { flush: 'post' })
function commitPendingSourceInputs(): void {
  // Change-only fields must commit before their owner can be replaced or hidden.
  for (const element of [...pendingSourceInputs.value]) {
    if ((element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement) && element.isConnected && !element.disabled && !element.readOnly) {
      element.dispatchEvent(new Event('change', { bubbles: true }))
    }
  }
}
function pruneSourceInputs(): void { pendingSourceInputs.value = new Set([...pendingSourceInputs.value].filter(element => element.isConnected)) }
const selectedNodeKeys = ref<string[]>([])
const canvas = ref<InstanceType<typeof WorkflowCanvas> | null>(null)
const adjustLoopKey = ref<string | null>(null)
const pendingMembership = shallowRef<{ label: string; before: string[]; after: string[]; error: string | null; next: WorkflowDefinitionV2DTO | null; revision: number } | null>(null)
function adjustLoop(key: string): void {
  if (topologyReadonly.value || pendingMembership.value || !definition.value?.nodes.some(node => node.key === key && node.type === 'loop')) return
  adjustLoopKey.value = adjustLoopKey.value === key ? null : key
}
function previewMembership(key: string, members: string[], base: WorkflowDefinitionV2DTO): void {
  if (!definition.value) return
  let next: WorkflowDefinitionV2DTO | null = null; let error: string | null = null
  try { next = setLoopMembership(base, key, members, {}) }
  catch (cause) { error = cause instanceof Error ? `${'field' in cause ? cause.field : 'body'}: ${cause.message}` : '成员调整无效' }
  const previous = definition.value.nodes.find(node => node.key === key)?.config.body
  const names = (keys: unknown[]) => keys.map(item => typeof item === 'string' ? nodeLabelOf(definition.value, item) : String(item))
  pendingMembership.value = { label: nodeLabelOf(definition.value, key), before: names(Array.isArray(previous) ? previous : []), after: names(members), error, next, revision: designer.revision.value }
}
function cancelMembership(): void { pendingMembership.value = null; canvas.value?.resetPreview?.() }
function confirmMembership(): void {
  const proposal = pendingMembership.value
  if (!proposal?.next || topologyReadonly.value || proposal.error) return
  if (proposal.revision !== designer.revision.value) { cancelMembership(); ElMessage.warning('成员预览已过期，请重新调整。'); return }
  if (designer.commitDocument(proposal.next)) pendingMembership.value = null
}
const snippetInputReady = computed(() => !topologyReadonly.value && !edgeDraftBlocked.value && !isValidating.value && !designer.graphConflict.value && !pendingSourceInputs.value.size)
/** 右键「粘贴到这里」暂存锚点；工具栏粘贴走画布中心。 */
let pendingPasteAnchor: { x: number; y: number } | null = null
function openSnippetPaste(anchor?: { x: number; y: number }): void {
  pendingPasteAnchor = anchor ? { ...anchor } : null
  snippet.open('paste')
}
const snippet = useWorkflowSnippet({
  capture: () => definition.value ? { definition: definition.value, selectedNodeKeys: selectedNodeKeys.value, canEdit: canEdit.value,
    inputReady: snippetInputReady.value, anchor: pendingPasteAnchor ?? canvas.value?.getAnchor?.() ?? { x: 0, y: 0 } } : null,
  applyPatch: (patch, anchor) => {
    try { designer.applySnippetPatch(patch, anchor) } finally { pendingPasteAnchor = null }
  },
})
function onSelectionChange(keys: string[]): void { selectedNodeKeys.value = keys.filter(key => key !== 'END' && definition.value?.nodes.some(node => node.key === key)) }
/** 伪节点 / 便签 ↔ 真实 DSL 的翻译层：注入只发生在视图，composable 与 applyV2Graph 永远看不到伪节点 id。 */
function onNoteRemove(id: string): void {
  if (!definition.value || topologyReadonly.value) return
  updateDefinition({ ...definition.value, ui_layout: removeComment(definition.value.ui_layout, id) })
}
function onNoteChange(payload: { id: string; text: string }): void {
  if (!definition.value || topologyReadonly.value) return
  updateDefinition({ ...definition.value, ui_layout: updateComment(definition.value.ui_layout, payload.id, { text: payload.text }) })
}
function onNoteResize(payload: { id: string; width: number; height: number }): void {
  if (!definition.value || topologyReadonly.value) return
  updateDefinition({ ...definition.value, ui_layout: updateComment(definition.value.ui_layout, payload.id, { width: payload.width, height: payload.height }) })
}
provide(CANVAS_NOTE_ACTIONS, { onRemove: onNoteRemove, onChange: onNoteChange, onResize: onNoteResize })
const canvasNodes = computed(() => {
  const real = nodes.value
  if (!definition.value) return real
  return [...buildIoNodes(definition.value), ...real, ...buildNoteNodes(definition.value.ui_layout)]
})
/** entry 连线只改 entry_point、不产生真实边；画布上以虚线展示边表达，否则用户看不到入口指向。 */
const canvasEdges = computed(() => {
  const mapped = edges.value
  const entry = definition.value?.entry_point
  if (!entry || !canvasNodes.value.some(node => node.id === entry)) return mapped
  return [{
    id: IO_ENTRY_EDGE_ID, source: IO_INPUT_NODE_ID, target: entry,
    selectable: false, deletable: false, style: { strokeDasharray: '8 4' },
    data: { edge: { source: IO_INPUT_NODE_ID, target: entry, condition: null, label: null } },
  }, ...mapped]
})
function onCanvasNodes(next: typeof nodes.value): void {
  if (pendingMembership.value) return
  if (topologyReadonly.value) return
  const removed = nodes.value.filter(node => node.id !== 'END' && !next.some(candidate => candidate.id === node.id)).map(node => node.id)
  if (removed.length) { void requestNodeDeletion(removed); return }
  const real = realCanvasNodes(next)
  const previous = nodes.value.filter(node => node.id !== 'END')
  const same = real.length === previous.length
    && real.every((node, index) => node.id === previous[index].id && node.position.x === previous[index].position.x && node.position.y === previous[index].position.y)
  if (!definition.value || !designer.baseline.value) return
  let nextDocument: WorkflowDefinitionV2DTO
  try { nextDocument = same ? definition.value : applyV2Graph(definition.value, real, edges.value, designer.baseline.value) }
  catch { updateNodes(real); return }
  const movedLoop = real.find(node => node.data?.node.type === 'loop' && nodes.value.some(previous => previous.id === node.id && (previous.position.x !== node.position.x || previous.position.y !== node.position.y)))
  if (movedLoop) {
    const previous = nodes.value.find(node => node.id === movedLoop.id)!
    const movingKeys = real.filter(node => nodes.value.some(item => item.id === node.id && (item.position.x !== node.position.x || item.position.y !== node.position.y))).map(node => node.id)
    const moved = moveLoopWithMembers(definition.value, movedLoop.id, { x: movedLoop.position.x - previous.position.x, y: movedLoop.position.y - previous.position.y }, movingKeys)
    nextDocument.ui_layout = { ...nextDocument.ui_layout, nodes: moved.ui_layout.nodes }
  }
  let uiLayout = nextDocument.ui_layout
  const inputNode = next.find(candidate => candidate.id === IO_INPUT_NODE_ID)
  if (inputNode) uiLayout = writeIoLayout(uiLayout, inputNode.position)
  for (const node of next) {
    const noteId = noteIdOf(node.id)
    if (noteId !== null) uiLayout = updateComment(uiLayout, noteId, { x: node.position.x, y: node.position.y })
  }
  const complete = { ...nextDocument, ui_layout: uiLayout }
  if (adjustLoopKey.value && !movedLoop) {
    const key = adjustLoopKey.value
    const loop = definition.value.nodes.find(node => node.key === key && node.type === 'loop')
    const bounds = canvas.value?.getLoopBounds?.(key)
    if (loop && bounds && Array.isArray(loop.config.body)) {
      const members = [...loop.config.body] as string[]
      for (const node of real) {
        const previous = nodes.value.find(item => item.id === node.id)
        if (!previous || node.data?.node.type === 'loop' || (node.position.x === previous.position.x && node.position.y === previous.position.y)) continue
        const inside = node.position.x + 80 >= bounds.x && node.position.x + 80 <= bounds.x + bounds.width && node.position.y + 35 >= bounds.y && node.position.y + 35 <= bounds.y + bounds.height
        const at = members.indexOf(node.id)
        if (inside && at < 0) members.push(node.id)
        if (!inside && at >= 0) members.splice(at, 1)
      }
      if (JSON.stringify(members) !== JSON.stringify(loop.config.body)) { previewMembership(key, members, complete); return }
    }
  }
  designer.commitDocument(complete)
}
function onCanvasEdges(next: typeof edges.value): void {
  updateEdges(edgesFromCanvas(next))
}
const selectedEdgeId = ref<string | null>(null)
const selectedNode = computed(() => definition.value?.nodes.find((node) => node.key === selectedNodeId.value) ?? null)
const selectedNodeIssues = computed(() => fieldIssues.value.filter(issue => issue.nodeKey === selectedNode.value?.key))
const selectedEdge = computed(() => {
  const index = selectedEdgeId.value?.match(/^v2-edge-(\d+)$/)?.[1]
  return index === undefined ? null : definition.value?.edges[Number(index)] ?? null
})
const selectedNodeText = ref('')
const nodeEditorGeneration = ref(0)
/** 无效 JSON / 未确认 key 草稿期间拒绝关闭，保证草稿留在弹窗里可修正。 */
const nodeConfigCloseBlocked = computed(() => nodeJsonInvalid.value || activeFormInvalid.value)
function keepNodeDraft(): void {
  if (legacyFormInvalid.value) return
  retainedNodeDraft.value = selectedNodeId.value
  void requestInspector(null)
}
function onRequestCloseNodeDialog(): void {
  void requestInspector(null)
}
const debugVisible = ref(false)
const panelTab = ref<'settings' | 'debug'>('settings')
const debugPanel = ref<InstanceType<typeof NodeDebugPanel> | null>(null)
function invalidateDebug(): void { debugPanel.value?.invalidate() }
function closeDebug(): void { invalidateDebug(); debugVisible.value = false; panelTab.value = 'settings' }
function onOpenDebug(): void { debugVisible.value = true; panelTab.value = 'debug' }
function onPanelTab(tab: 'settings' | 'debug'): void {
  panelTab.value = tab
  if (tab === 'debug' && !isNewMode.value) debugVisible.value = true
}
const menuVisible = ref(false)
const menuX = ref(0)
const menuY = ref(0)
const menuFlowPos = ref({ x: 0, y: 0 })
const menuNodeId = ref<string | null>(null)
const nodePicker = ref<InstanceType<typeof NodePickerDialog> | null>(null)
const dslPreview = ref<InstanceType<typeof DslPreviewDialog> | null>(null)
const dslImport = ref<InstanceType<typeof DslImportDialog> | null>(null)
let importContext: { workflowId: string; revision: number } | null = null
function openImportDsl(): void {
  if (!definition.value || topologyReadonly.value || edgeDraftBlocked.value) return
  importContext = { workflowId: definition.value.workflow_id, revision: designer.revision.value }
  dslImport.value?.open()
}
const secretsDialog = ref<InstanceType<typeof WorkflowSecretsDialog> | null>(null)
const ioPanel = ref<InstanceType<typeof WorkflowIoPanel> | null>(null)
const metaPanel = ref<InstanceType<typeof WorkflowMetaPanelV2> | null>(null)
const ioSlot = ref<'input' | 'output'>('input')
const DEBUGGABLE_TYPES = ['llm', 'http', 'python', 'react', 'subworkflow']
const menuTestRunBlocked = computed(() => {
  if (!menuNodeId.value || isNewMode.value) return '新建工作流需先保存一次才能临时调试'
  const node = definition.value?.nodes.find(candidate => candidate.key === menuNodeId.value)
  if (!node) return '节点不存在'
  if (node.type === 'loop') return 'loop 容器请使用 Task 试运行'
  if (!DEBUGGABLE_TYPES.includes(node.type)) return '该节点类型暂不支持临时调试'
  return ''
})
const paneMenuItems = computed<ContextMenuItem[]>(() => [
  { id: 'add-node', label: '添加节点', disabled: topologyReadonly.value || edgeDraftBlocked.value, hint: draftBlockersText.value || undefined },
  { id: 'add-comment', label: '添加注释', disabled: topologyReadonly.value || edgeDraftBlocked.value || !definition.value, hint: draftBlockersText.value || undefined },
  { id: 'paste-here', label: '粘贴到这里', disabled: !snippetInputReady.value, hint: draftBlockersText.value || '请先处理未保存的草稿' },
  { id: 'export-dsl', label: '导出 DSL' },
  { id: 'import-dsl', label: '导入 DSL', disabled: topologyReadonly.value || edgeDraftBlocked.value, hint: draftBlockersText.value || undefined },
])
const nodeMenuItems = computed<ContextMenuItem[]>(() => [
  { id: 'configure', label: '配置节点', disabled: edgeDraftBlocked.value || nodeJsonInvalid.value || metaInvalid.value || activeFormInvalid.value },
  { id: 'test-run', label: '测试运行', disabled: Boolean(menuTestRunBlocked.value), hint: menuTestRunBlocked.value || undefined },
  { id: 'remove', label: '删除节点', danger: true, disabled: topologyReadonly.value || edgeDraftBlocked.value },
])
const menuItems = computed(() => menuNodeId.value ? nodeMenuItems.value : paneMenuItems.value)
function onPaneContextMenu(payload: { clientX: number; clientY: number; flowPosition: { x: number; y: number } }): void {
  menuX.value = payload.clientX
  menuY.value = payload.clientY
  menuFlowPos.value = { ...payload.flowPosition }
  menuNodeId.value = null
  menuVisible.value = true
}
function onNodeContextMenu(payload: { clientX: number; clientY: number; flowPosition: { x: number; y: number }; nodeId: string }): void {
  const ioSlot = ioIdOf(payload.nodeId)
  if (ioSlot === 'input') {
    void openIo('input')
    return
  }
  if (isNoteNodeId(payload.nodeId)) return
  menuX.value = payload.clientX
  menuY.value = payload.clientY
  menuFlowPos.value = { ...payload.flowPosition }
  menuNodeId.value = payload.nodeId
  menuVisible.value = true
}
function closeContextMenu(): void {
  menuVisible.value = false
  menuNodeId.value = null
}
function onMenuAction(id: string): void {
  const nodeId = menuNodeId.value
  closeContextMenu()
  if (id === 'add-node') { openNodePicker(menuFlowPos.value); return }
  if (id === 'add-comment') { onAddComment(); return }
  if (id === 'paste-here') { openSnippetPaste(menuFlowPos.value); return }
  if (id === 'export-dsl') { dslPreview.value?.open(); return }
  if (id === 'import-dsl') { openImportDsl(); return }
  if (!nodeId) return
  if (id === 'configure') { onSelectNode(nodeId); return }
  if (id === 'test-run') { void onSelectNode(nodeId).then(allowed => { if (allowed) onOpenDebug() }); return }
  if (id === 'remove') { onRemoveNode(nodeId); return }
}
function onAddComment(): void {
  if (!definition.value || topologyReadonly.value || edgeDraftBlocked.value) return
  const { uiLayout } = addComment(definition.value.ui_layout, menuFlowPos.value)
  updateDefinition({ ...definition.value, ui_layout: uiLayout })
}
function onImportDsl(text: string): void {
  if (!definition.value || !canEdit.value || isSaving.value) return
  const context = importContext; importContext = null
  if (!context || context.workflowId !== definition.value.workflow_id || context.revision !== designer.revision.value) { ElMessage.warning('导入已过期，请重新打开。'); return }
  if (metaInvalid.value || nodeFormInvalid.value) return
  try {
    jsonText.value = text
    jsonInvalid.value = !replaceDefinition(JSON.parse(text))
  } catch { jsonInvalid.value = true }
}
const metaErrors = ref<Record<string, boolean>>({})
function onMetaValidity(region: string, invalid: boolean): void { metaErrors.value[region] = invalid; metaInvalid.value = Object.values(metaErrors.value).some(Boolean); if (invalid) invalidateCatalog() }
function onDraftChange(): void { invalidateDebug(); invalidateCatalog() }
function onDraftInputCapture(event: Event): void {
  const target = event.target
  if (!(target instanceof Element) || !target.closest('[data-workflow-draft]') || target.closest('[data-node-debug]')) return
  // Capture precedes child handlers, including staged/invalid text that never updates the DSL.
  invalidateCatalog()
  invalidateDebug()
  snippet.close()
  const pending = new Set([...pendingSourceInputs.value].filter(element => element.isConnected))
  if (event.type === 'input' && target.matches('textarea, input:not([type=checkbox]):not([type=radio])')) {
    pending.add(target)
    sourceInputTarget = target
    queueMicrotask(() => { if (sourceInputTarget === target) sourceInputTarget = null })
  } else if (event.type === 'change') pending.delete(target)
  pendingSourceInputs.value = pending
}
watch(definition, () => {
  invalidateDebug()
  document.querySelectorAll('[data-issue-focused]').forEach(element => element.removeAttribute('data-issue-focused'))
  // A synchronous input handler already committed this element; @change-only fields wait.
  if (sourceInputTarget) {
    const pending = new Set(pendingSourceInputs.value); pending.delete(sourceInputTarget); pendingSourceInputs.value = pending
  }
}, { deep: true, flush: 'sync' })
watch(selectedNodeId, () => { nodeAdvancedJsonOpen.value = false; legacyFormInvalid.value = false; nodeJsonInvalid.value = false; closeDebug(); void nextTick(pruneSourceInputs) }, { flush: 'sync' })
watch(() => [route.name, route.params.workflowId], () => { closeDebug(); snippet.close(); selectedNodeKeys.value = []; pendingSourceInputs.value = new Set(); sourceInputTarget = null }, { flush: 'sync' })
watch(canEdit, invalidateDebug, { flush: 'sync' })
onBeforeUnmount(() => { finishInspectorDecision(false); closeDebug(); pendingSourceInputs.value = new Set(); sourceInputTarget = null })

watch(definition, (value) => { if (!jsonInvalid.value) jsonText.value = value ? JSON.stringify(value, null, 2) : '' }, { immediate: true })
watch(selectedNode, (value) => {
  const stored = value ? fieldDrafts.read({ nodeKey: value.key, fieldPath: ['$node-json'] }) : null
  if (stored) { selectedNodeText.value = stored.raw; nodeJsonInvalid.value = stored.error !== null }
  else if (!nodeJsonInvalid.value) selectedNodeText.value = value ? JSON.stringify(value, null, 2) : ''
}, { immediate: true })

function onDocumentInput(event: Event): void {
  if (!canEdit.value || isSaving.value || designer.publicationRefreshRequired.value) return
  if (metaInvalid.value || nodeFormInvalid.value) {
    (event.target as HTMLTextAreaElement).value = jsonText.value
    return
  }
  invalidateCatalog()
  jsonText.value = (event.target as HTMLTextAreaElement).value
  try {
    jsonInvalid.value = !replaceDefinition(JSON.parse(jsonText.value))
  } catch {
    jsonInvalid.value = true
  }
}

function onNodeInput(event: Event): void {
  if (!canEdit.value || isSaving.value || designer.publicationRefreshRequired.value) return
  if (activeFormInvalid.value) { (event.target as HTMLTextAreaElement).value = selectedNodeText.value; return }
  invalidateCatalog()
  selectedNodeText.value = (event.target as HTMLTextAreaElement).value
  if (!definition.value || !selectedNodeId.value) return
  try {
    const edited = JSON.parse(selectedNodeText.value) as WorkflowDefinitionV2DTO['nodes'][number]
    nodeJsonInvalid.value = !updateNodeJson(selectedNodeId.value, edited)
  } catch { nodeJsonInvalid.value = true }
  const owner = { nodeKey: selectedNodeId.value, fieldPath: ['$node-json'] }
  if (nodeJsonInvalid.value) fieldDrafts.write(owner, { raw: selectedNodeText.value, mode: 'json', error: '节点 JSON 结构无效' })
  else fieldDrafts.clear(owner)
}

function onWorkflowIdInput(event: Event): void {
  if (!definition.value || !isNewMode.value || !canEdit.value || isSaving.value) return
  replaceDefinition({ ...definition.value, workflow_id: (event.target as HTMLInputElement).value })
}

function onEntryPointChange(event: Event): void {
  if (!definition.value || !canEdit.value || isSaving.value) return
  replaceDefinition({ ...definition.value, entry_point: (event.target as HTMLSelectElement).value })
}

function onMetaPatch(patch: Partial<WorkflowDefinitionV2DTO>): void {
  if (!definition.value || !canEdit.value || isSaving.value || jsonInvalid.value || nodeJsonInvalid.value) return
  updateDefinition({ ...definition.value, ...patch })
}

async function onSelectNode(id: string | null): Promise<boolean> {
  if (menuVisible.value) closeContextMenu()
  if (id !== null && isIoNodeId(id)) {
    const slot = ioIdOf(id)
    if (slot) await openIo(slot)
    return true
  }
  if (id !== null && isNoteNodeId(id)) return false
  if (id === null) return requestInspector({ kind: 'structure' })
  if (!definition.value?.nodes.some(node => node.key === id)) return false
  if (!await requestInspector({ kind: 'node', key: id })) return false
  selectedEdgeId.value = null
  selectedNodeId.value = id
  retainedNodeDraft.value = null
  return true
}

function revealIssueField(target: HTMLElement): void {
  for (let parent = target.parentElement; parent; parent = parent.parentElement) {
    if (parent instanceof HTMLDetailsElement) parent.open = true
  }
  target.setAttribute('data-issue-focused', 'true')
  target.scrollIntoView?.({ block: 'nearest' })
  const input = target.matches('input,textarea,select,button') ? target : target.querySelector<HTMLElement>('input,textarea,select,button')
  input?.focus()
}
async function onLocatedIssueClick(issue: LocatedV2Issue): Promise<void> {
  if (!definition.value || !isCurrentV2Issue(issue, definition.value)) { ElMessage.warning('定位已过期，请重新预检。'); return }
  const field = issue.field.replace(/^\//, '').replace(/^definition\//, '').split('/')
  let allowed = true
  if (issue.nodeKey || issue.edgeId) allowed = await onIssueClick(issue.nodeKey, issue.edgeId)
  else if (field[0] === 'inputs' || field[0] === 'outputs') {
    const slot = field[0] === 'inputs' ? 'input' : 'output'
    allowed = await requestInspector({ kind: slot }); if (allowed) ioSlot.value = slot
  } else if (['kind', 'name', 'description', 'features', 'config', 'state', 'max_cycles', 'entry_point', 'workflow_id'].includes(field[0])) allowed = await requestInspector({ kind: 'properties' })
  else openAdvancedJson()
  if (!allowed || !definition.value || !isCurrentV2Issue(issue, definition.value)) return
  if (issue.nodeKey) { panelTab.value = 'settings'; canvas.value?.focusNode?.(issue.nodeKey) }
  await nextTick()
  if (!definition.value || !isCurrentV2Issue(issue, definition.value)) return
  const relative = issue.nodeKey || issue.edgeId ? field.slice(2) : field
  const scope = issue.nodeKey ? document.querySelector('[data-testid="inspector-node"]')
    : issue.edgeId ? document.querySelector('[data-testid="condition-edge-panel"]')
    : document.querySelector(field[0] === 'inputs' || field[0] === 'outputs' ? '[data-testid="io-schema-panel"]' : '[data-testid="inspector-properties"]')
  const candidates = Array.from(scope?.querySelectorAll<HTMLElement>('[data-workflow-field-owner]') ?? [])
  const target = candidates.map(element => {
    try {
      const owner = JSON.parse(element.dataset.workflowFieldOwner ?? '{}')
      if ((issue.nodeKey && owner.nodeKey !== issue.nodeKey) || !Array.isArray(owner.fieldPath)) return null
      const path = owner.fieldPath as string[]
      return path.every((part, i) => relative[i] === part) ? { element, length: path.length } : null
    } catch { return null }
  }).filter((item): item is { element: HTMLElement; length: number } => item !== null).sort((a, b) => b.length - a.length)[0]?.element
    ?? (issue.nodeKey && relative[0] === 'name' ? scope?.querySelector<HTMLElement>('[data-testid="node-name"]') : null)
    ?? (issue.edgeId ? scope?.querySelector<HTMLElement>(relative[0] === 'label' ? '[data-testid="edge-label"]' : '[data-testid="edge-target"]') : null)
  if (target) { revealIssueField(target); return }
  if (issue.nodeKey) {
    nodeAdvancedJsonOpen.value = true; await nextTick()
    if (definition.value && isCurrentV2Issue(issue, definition.value)) document.querySelector<HTMLTextAreaElement>('[data-testid="node-json"]')?.focus()
  } else if (!issue.edgeId) {
    openAdvancedJson(); await nextTick()
    if (definition.value && isCurrentV2Issue(issue, definition.value)) document.querySelector<HTMLTextAreaElement>('[data-testid="workflow-json"]')?.focus()
  }
}

async function onIssueClick(nodeKey?: string, edgeId?: string): Promise<boolean> {
  if (edgeId) return onSelectEdge(edgeId)
  return onSelectNode(nodeKey ?? null)
}

function onNodePatch(patch: Partial<NodeV2DTO>): void {
  if (!selectedNode.value || !canEdit.value || isSaving.value || nodeJsonInvalid.value || jsonInvalid.value) return
  const next = patchWorkflowNode(definition.value!, selectedNode.value.key, patch)
  if (selectedNode.value.type === 'loop') {
    const body = next.nodes.find(node => node.key === selectedNode.value!.key)!.config.body
    if (Array.isArray(body) && body.every(key => typeof key === 'string') && JSON.stringify(body) !== JSON.stringify(selectedNode.value.config.body)) { previewMembership(selectedNode.value.key, body as string[], next); return }
  }
  if (selectedNode.value.type === 'output') next.outputs = mergeTaskOutputFields(next, descriptorState.collection.value)
  designer.commitDocument(next)
}
let deletionGeneration = 0
const pendingDeletion = ref<{ keys: string[]; fingerprint: string; routeGeneration: number; generation: number } | null>(null)
const deletionIssues = ref<string[]>([])
function onRemoveNode(key: string): void { void requestNodeDeletion([key]) }
async function requestNodeDeletion(keys: string[], loopPolicy?: 'keep-members' | 'delete-members'): Promise<void> {
  if (topologyReadonly.value || !definition.value) return
  const captured = pendingDeletion.value ?? { keys: [...keys], fingerprint: JSON.stringify(definition.value), routeGeneration: routeLoadGeneration, generation: ++deletionGeneration }
  if (captured.fingerprint !== JSON.stringify(definition.value) || captured.routeGeneration !== routeLoadGeneration) { pendingDeletion.value = null; return }
  if (!loopPolicy && definition.value.nodes.some(node => captured.keys.includes(node.key) && node.type === 'loop')) {
    pendingDeletion.value = captured
    return
  }
  pendingDeletion.value = null
  const plan = planNodeDeletion(definition.value, captured.keys, loopPolicy ?? 'keep-members')
  if (!plan.deletedKeys.length) return
  const impacts = plan.affectedPaths.length ? `保留的引用需要修复：${plan.affectedPaths.join('；')}。` : ''
  await useConfirm(`删除 ${plan.deletedKeys.length} 个节点？${impacts}`, async () => {
    if (captured.generation !== deletionGeneration || captured.routeGeneration !== routeLoadGeneration || captured.fingerprint !== JSON.stringify(definition.value) || topologyReadonly.value) throw new Error('stale_deletion')
    replaceDefinition(plan.nextDefinition)
    deletionIssues.value = plan.affectedPaths
    if (selectedNodeId.value && plan.deletedKeys.includes(selectedNodeId.value)) selectedNodeId.value = null
    selectedNodeKeys.value = selectedNodeKeys.value.filter(key => !plan.deletedKeys.includes(key))
  }, { title: '删除节点', successMessage: '节点已删除' })()
}
function chooseLoopDeletion(policy: 'keep-members' | 'delete-members'): void {
  if (pendingDeletion.value) void requestNodeDeletion(pendingDeletion.value.keys, policy)
}
function cancelNodeDeletion(): void { deletionGeneration++; pendingDeletion.value = null }
function onDeleteKey(event: KeyboardEvent): void {
  if (!['Delete', 'Backspace'].includes(event.key) || event.defaultPrevented || event.isComposing || composingInput.value || hasVisibleWorkflowDialog()) return
  const target = event.target
  if (target instanceof Element && target.closest('input, textarea, select, [contenteditable="true"], [role="textbox"], [role="dialog"]')) return
  if (topologyReadonly.value || edgeDraftBlocked.value || pendingDeletion.value || !selectedNodeKeys.value.length) return
  event.preventDefault()
  void requestNodeDeletion(selectedNodeKeys.value)
}
async function discardNodeDraft(): Promise<void> {
  if (!selectedNode.value) return
  const key = selectedNode.value.key
  const revision = designer.revision.value
  const routeGeneration = routeLoadGeneration
  await useConfirm('放弃该节点尚未提交的无效文本？已提交的配置仍保留。', async () => {
    if (selectedNode.value?.key !== key || revision !== designer.revision.value || routeGeneration !== routeLoadGeneration) throw new Error('stale_draft')
    nodeJsonInvalid.value = false
    legacyFormInvalid.value = false
    fieldDrafts.discardNode(key)
    selectedNodeText.value = JSON.stringify(selectedNode.value, null, 2)
    retainedNodeDraft.value = null
    nodeEditorGeneration.value++
    const switching = inspectorDecision.value !== null
    finishInspectorDecision(true)
    if (!switching) void requestInspector(null)
    void nextTick(pruneSourceInputs)
  }, { successMessage: '无效草稿已放弃' })()
}
const pickerOpen = ref(false)
const adjacentSource = shallowRef<{ key: string; revision: number } | null>(null)
const pendingAdd = shallowRef<{ node: NodeV2DTO; position: { x: number; y: number }; source: string; sourceLabel: string; revision: number; canConnect: boolean; reason: string } | null>(null)
function openNodePicker(position: { x: number; y: number }, source?: string): void {
  if (topologyReadonly.value || edgeDraftBlocked.value || pendingAdd.value) return
  adjacentSource.value = source ? { key: source, revision: designer.revision.value } : null
  nodePicker.value?.open(position)
}
function onAdjacentAdd(payload: { source: string; position: { x: number; y: number } }): void { openNodePicker(payload.position, payload.source) }
function selectAddedNode(key: string): void {
  selectedEdgeId.value = null
  void onSelectNode(key)
  selectedNodeKeys.value = [key]
  void nextTick(() => canvas.value?.focusNode?.(key))
}
function confirmAdjacentAdd(connect: boolean): void {
  const proposal = pendingAdd.value
  if (!proposal || !definition.value || topologyReadonly.value) return
  if (proposal.revision !== designer.revision.value) { pendingAdd.value = null; ElMessage.warning('添加预览已过期，请重新选择。'); return }
  const next = addWorkflowNode(definition.value, proposal.node, proposal.position)
  if (connect && proposal.canConnect) next.edges.push({ source: proposal.source, target: proposal.node.key, condition: null, label: null })
  if (designer.commitDocument(next)) { pendingAdd.value = null; selectAddedNode(proposal.node.key) }
}
function onAddNode(payload: NodePickerPick): void {
  if (edgeDraftBlocked.value || topologyReadonly.value || !definition.value) return
  const type = payload.kind === 'output' ? 'output' : payload.type
  if (type === 'output' && definition.value.kind !== 'task') return
  const descriptor = descriptorState.descriptors.value.find(item => item.type === type)
  if (!descriptorState.authoritative.value || !descriptor) { ElMessage.warning('请先成功加载节点配置，再添加节点。'); return }
  const defaults = createNodeDefaults(type, descriptor)
  const node: NodeV2DTO = { key: nextNodeKey(), type, name: nextNodeDisplayName(type, definition.value.nodes.map(n => n.name)), ...defaults, is_answer: false }
  const requested = payload.position
  const position = requested && Number.isFinite(requested.x) && Number.isFinite(requested.y)
    ? { x: requested.x, y: requested.y }
    : { x: 100 + definition.value.nodes.length % 4 * 200, y: 100 + Math.floor(definition.value.nodes.length / 4) * 180 }
  const source = adjacentSource.value
  adjacentSource.value = null
  if (source) {
    if (source.revision !== designer.revision.value) { ElMessage.warning('添加位置已过期，请重新选择。'); return }
    const next = addWorkflowNode(definition.value, node, position)
    const verdict = canConnectTaskNodes(next, source.key, node.key)
    const conditional = definition.value.edges.some(edge => edge.source === source.key && edge.condition !== null)
    const loopBoundary = definition.value.nodes.find(item => item.key === source.key)?.type === 'loop' || node.type === 'loop' || loopBodyMembers(definition.value).has(source.key)
    const reason = !verdict.ok ? verdict.hint : conditional ? '已有条件分支；本次仅添加，分支连线请显式编辑。' : loopBoundary ? '涉及循环边界；本次仅添加，请显式配置成员和连线。' : ''
    pendingAdd.value = { node, position, source: source.key, sourceLabel: nodeLabelOf(definition.value, source.key), revision: source.revision, canConnect: !reason, reason }
    return
  }
  if (designer.commitDocument(addWorkflowNode(definition.value, node, position))) selectAddedNode(node.key)
}
function onConnect(edge: { source: string; target: string }): void {
  if (edgeDraftBlocked.value || topologyReadonly.value || !definition.value) return
  // 输入 → X：设 entry_point，不产生真实边。
  if (edge.source === IO_INPUT_NODE_ID) {
    if (!definition.value.nodes.some(n => n.key === edge.target)) return
    const verdict = canBeEntryPoint(definition.value, edge.target)
    if (!verdict.ok) { ElMessage.warning(verdict.hint); return }
    replaceDefinition({ ...definition.value, entry_point: edge.target })
    return
  }
  const verdict = canConnectTaskNodes(definition.value, edge.source, edge.target)
  if (!verdict.ok) { ElMessage.warning(verdict.hint); return }
  if (!definition.value.nodes.some(n => n.key === edge.source) || (edge.target !== 'END' && !definition.value.nodes.some(n => n.key === edge.target))) return
  replaceDefinition({ ...definition.value, edges: [...definition.value.edges, { ...edge, condition: null, label: null }] })
}
async function onSelectEdge(id: string): Promise<boolean> {
  if (!definition.value?.edges[Number(id.replace('v2-edge-', ''))]) return false
  if (!await requestInspector({ kind: 'edge', id })) return false
  selectedEdgeId.value = id
  return true
}
function onEdgeConfirm(patch: Pick<EdgeV2DTO, 'target' | 'condition' | 'label'>, revision: number): boolean {
  if (topologyReadonly.value || !definition.value || !selectedEdgeId.value) return false
  if (revision !== designer.revision.value) { ElMessage.warning('分支编辑已过期，请明确放弃旧修改后重新编辑。'); return false }
  const index = Number(selectedEdgeId.value.replace('v2-edge-', ''))
  const original = definition.value.edges[index]
  if (!original) return false
  const verdict = canConnectTaskNodes({ ...definition.value, edges: definition.value.edges.filter((_, i) => i !== index) }, original.source, patch.target)
  if (!verdict.ok) { ElMessage.warning(verdict.hint); return false }
  return designer.commitDocument({ ...definition.value, edges: definition.value.edges.map((edge, i) => i === index ? { ...edge, ...patch } : edge) })
}

function removeEdge(): void {
  if (edgeDraftBlocked.value || topologyReadonly.value || !definition.value) return
  const index = Number(selectedEdgeId.value?.replace('v2-edge-', ''))
  const edges = definition.value.edges.filter((_, i) => i !== index)
  replaceDefinition({ ...definition.value, edges })
  selectedEdgeId.value = null
}
function onDraftValidity(invalid: boolean, owner?: string, managed = false): void {
  if (owner !== undefined && owner !== selectedNodeId.value) return
  invalidateDebug()
  if (!managed) legacyFormInvalid.value = invalid && !fieldDrafts.blockingReasons.value.some(item => item.owner.nodeKey === selectedNodeId.value)
  if (invalid) invalidateCatalog()
}
async function onPreflight(): Promise<void> {
  if (edgeDraftBlocked.value || jsonInvalid.value || nodeJsonInvalid.value || metaInvalid.value || nodeFormInvalid.value) return
  await preflight()
}
async function onSave(): Promise<void> {
  if (outputSemanticInvalid.value) { ElMessage.warning('请先修复输出字段引用'); return }
  if (edgeDraftBlocked.value || jsonInvalid.value || nodeJsonInvalid.value || metaInvalid.value || nodeFormInvalid.value) return
  lastSaveFailed.value = false
  const saved = await save()
  lastSaveFailed.value = !saved
  contractRefreshRevision.value++
  if (saved && !isDirty.value && isNewMode.value && definition.value?.workflow_id) {
    await router.replace({ name: 'workflow-design', params: { workflowId: definition.value.workflow_id } })
  }
}

async function confirmDiscard(): Promise<boolean> {
  if (composingInput.value) return false
  commitPendingSourceInputs()
  if (saving.value) return false
  if (!edgeDraftBlocked.value && !isDirty.value && !jsonInvalid.value && !nodeJsonInvalid.value && !metaInvalid.value && !nodeFormInvalid.value) return true
  try {
    await ElMessageBox.confirm('有未保存的修改，确定要离开吗？', '未保存提示', {
      confirmButtonText: '确定离开', cancelButtonText: '取消', type: 'warning',
    })
    return true
  } catch { return false }
}

onBeforeRouteLeave(async () => {
  const allowed = await confirmDiscard()
  if (allowed) leavingIdentity.value = true
  return allowed
})
onBeforeRouteUpdate(confirmDiscard)

function resetRouteDraft(): void {
  finishInspectorDecision(false)
  inspector.reset()
  retainedNodeDraft.value = null
  nodeAdvancedJsonOpen.value = false
  advancedJsonOpen.value = false
  lastSaveFailed.value = false
  rightOpen.value = true
  bottomOpen.value = false
  issuesExpanded.value = false
  actionsBusy.value = false
  importContext = null
  dslImport.value?.close()
  cancelNodeDeletion()
  deletionIssues.value = []
  fieldDrafts.reset()
  jsonInvalid.value = false
  nodeJsonInvalid.value = false
  outputSemanticInvalid.value = false
  metaErrors.value = {}
  metaInvalid.value = false
  legacyFormInvalid.value = false
  selectedEdgeId.value = null
  closeContextMenu()
  pendingPasteAnchor = null
  pendingAdd.value = null
  pendingMembership.value = null
  adjustLoopKey.value = null
  adjacentSource.value = null
  pickerOpen.value = false
}

watch(() => [route.name, route.params.workflowId] as const, ([name, workflowId]) => {
  const current = ++routeLoadGeneration
  routeReady.value = false
  resetRouteDraft()
  if (name === 'workflow-new-design') startNew(newInitFromQuery())
  else if (typeof workflowId === 'string') void load(workflowId, true).then(() => {
    if (current === routeLoadGeneration) routeReady.value = true
  })
}, { immediate: true })

function onBeforeUnload(event: BeforeUnloadEvent): void {
  if (pendingSourceInputs.value.size || edgeDraftBlocked.value || isDirty.value || jsonInvalid.value || nodeJsonInvalid.value || metaInvalid.value || nodeFormInvalid.value) event.preventDefault()
}

const composingInput = ref(false)
const historyBlocked = computed(() => composingInput.value || topologyReadonly.value || edgeDraftBlocked.value || advancedJsonOpen.value || nodeAdvancedJsonOpen.value || pendingDeletion.value !== null || snippet.visible.value || pickerOpen.value || pendingAdd.value !== null || pendingMembership.value !== null)
useWorkflowEditorShortcuts({ composing: composingInput, blocked: () => historyBlocked.value, canUndo: () => designer.canUndo.value, canRedo: () => designer.canRedo.value, undo: designer.undo, redo: designer.redo })
onMounted(() => { window.addEventListener('beforeunload', onBeforeUnload); document.addEventListener('keydown', onDeleteKey) })
onBeforeUnmount(() => { window.removeEventListener('beforeunload', onBeforeUnload); document.removeEventListener('keydown', onDeleteKey) })
onMounted(() => { void refreshCapabilities(); void descriptorState.load() })
</script>

<template>
  <div class="workflow-designer-view" @input.capture="onDraftInputCapture" @change.capture="onDraftInputCapture">
    <div class="designer-toolbar">
      <span data-testid="designer-save-state" :class="{ 'is-dirty': hasBlockingDraft }">{{ saveState }}</span>
      <div class="designer-toolbar__actions">
        <button v-if="canEdit" data-testid="editor-add-node" class="app-btn app-btn--secondary" :disabled="topologyReadonly || edgeDraftBlocked || pickerOpen || !!pendingAdd" @click="openNodePicker(canvas?.getAnchor?.() ?? { x: 0, y: 0 })">添加节点</button>
        <button data-testid="editor-undo" class="app-btn app-btn--secondary" :disabled="!designer.canUndo.value || historyBlocked" @click="designer.undo()">撤销</button>
        <button data-testid="editor-redo" class="app-btn app-btn--secondary" :disabled="!designer.canRedo.value || historyBlocked" @click="designer.redo()">重做</button>
        <button v-if="canEdit" data-testid="snippet-copy-button" class="app-btn app-btn--secondary" :disabled="!snippetInputReady || !selectedNodeKeys.length" @click="snippet.open('copy')">复制选区</button>
        <button v-if="canEdit" data-testid="snippet-paste-button" class="app-btn app-btn--secondary" :disabled="!snippetInputReady" @click="openSnippetPaste()">粘贴片段</button>
        <button v-if="canEdit" data-testid="preflight-button" class="designer-toolbar__btn" :disabled="!canSave || edgeDraftBlocked || jsonInvalid || nodeJsonInvalid || metaInvalid || nodeFormInvalid" @click="onPreflight">{{ isValidating ? '预检中...' : '预检（不保存）' }}</button>
        <button v-if="canEdit" data-testid="save-button" class="designer-toolbar__btn designer-toolbar__save" :disabled="isSaving || !canSave || outputSemanticInvalid || edgeDraftBlocked || jsonInvalid || nodeJsonInvalid || metaInvalid || nodeFormInvalid" @click="onSave">{{ isSaving ? '保存中...' : '保存' }}</button>
        <details ref="advancedMenu" class="designer-advanced" data-testid="designer-advanced" @click.capture="closeAdvancedMenu" @keydown="closeAdvancedMenu">
          <summary>更多操作</summary><div class="designer-advanced__menu" aria-label="工作流高级操作">
        <button data-testid="properties-button" class="designer-toolbar__btn" @click="requestInspector({ kind: 'properties' })">属性</button>
        <button data-testid="results-button" class="designer-toolbar__btn" :disabled="!definition || edgeDraftBlocked || jsonInvalid || nodeJsonInvalid || metaInvalid || nodeFormInvalid" @click="openIo('output')">{{ definition?.kind === 'chat' ? 'Answer 出口' : '返回结果' }}</button>
        <button data-testid="secrets-button" class="designer-toolbar__btn" @click="secretsDialog?.open()">Secrets</button>
        <button data-testid="yaml-preview-button" class="designer-toolbar__btn" @click="dslPreview?.open()">预览</button>
        <button v-if="canEdit" data-testid="dsl-import-button" class="designer-toolbar__btn" :disabled="topologyReadonly || edgeDraftBlocked" @click="openImportDsl">导入</button>
        <button v-if="!isNewMode" data-testid="catalog-button" class="designer-toolbar__btn" :disabled="edgeDraftBlocked || isDirty || isSaving || isValidating || jsonInvalid || nodeJsonInvalid || metaInvalid || nodeFormInvalid" @click="loadCatalog">读取已保存目录</button>
        <span data-testid="catalog-status">{{ catalog ? '权威目录' : '暂定候选' }}</span>
        <button data-testid="advanced-json-button" class="app-btn app-btn--secondary" @click="openAdvancedJson">高级工作流 JSON</button>
          </div>
        </details>
      </div>
    <WorkflowActionsV2 v-if="definition && !isNewMode && routeReady" :definition="definition" :task-controller="taskController" task-dock version-dock @request-task="openTask" @request-versions="openVersions" :can-edit="canEdit" :blocked="designer.publicationRefreshRequired.value || isDirty || isSaving || isValidating || edgeDraftBlocked || jsonInvalid || nodeJsonInvalid || metaInvalid || nodeFormInvalid" @busy="actionsBusy = $event" @published="onWorkflowPublished" @issue="onLocatedIssueClick($event)" />
    </div>
    <button v-if="fieldIssues.length || jsonInvalid || nodeJsonInvalid || draftBlockers.length" type="button" class="designer-problems" data-testid="workspace-problems" @click="showStructure(); issuesExpanded = true">问题 · {{ fieldIssues.length + Number(jsonInvalid) + Number(nodeJsonInvalid) + draftBlockers.length }}</button>
    <p v-if="designer.publicationRefreshRequired.value" role="alert" data-testid="publication-refresh-required">发布已完成，正文状态待刷新。<button class="app-btn app-btn--secondary" :disabled="isSaving" @click="designer.refreshPublished()">重试刷新</button></p>
    <p v-if="descriptorState.error.value" data-testid="descriptors-error" role="status" class="designer-draft-blockers">{{ descriptorState.error.value }} <button type="button" class="app-btn app-btn--secondary" data-testid="descriptors-retry" @click="descriptorState.refresh()">重试</button></p>
    <p v-else-if="descriptorState.loading.value" data-testid="descriptors-loading" role="status" class="designer-draft-blockers">正在加载节点配置…</p>

    <p v-if="isNewMode" data-testid="debug-create-first">临时调试前请先创建并保存工作流一次。</p>


    <WorkflowWorkspace ref="workspace" :right-open="rightOpen" :right-title="rightTitle" @update:right-open="requestRightOpen" :bottom-open="bottomOpen" @update:bottom-open="requestBottomOpen" :bottom-available="!!definition" bottom-title="变量与运行实例">
      <template #canvas>
      <WorkflowCanvas ref="canvas" :topology-target="topologyTarget" :adjust-loop-key="adjustLoopKey" @adjust-loop="adjustLoop" @adjacent-add="onAdjacentAdd" @selection-change="onSelectionChange" :executions="canvasExecutions" :selected-execution-key="selectedExecutionKey" @select-execution="openNodeExecutions" :nodes="canvasNodes" :edges="canvasEdges" :readonly="!!pendingMembership || designer.publicationRefreshRequired.value || edgeDraftBlocked || !canEdit || !definition || isSaving || nodeFormInvalid || nodeJsonInvalid || jsonInvalid || metaInvalid" @delete-nodes="requestNodeDeletion" @update:nodes="onCanvasNodes" @update:edges="onCanvasEdges" @select-node="onSelectNode" @select-edge="onSelectEdge" @connect="onConnect" @pane-context-menu="onPaneContextMenu" @node-context-menu="onNodeContextMenu">
        <template #branches><BranchPanel v-if="definition" :definition="definition" :revision="designer.revision.value" :source="selectedNodeId" :readonly="topologyReadonly || edgeDraftBlocked || !!pendingAdd" @reorder="reorderBranches" @edit="editBranch" @remove="removeBranch" /></template>
      </WorkflowCanvas>
      </template>
      <template #right>
      <VersionSummaryPanel ref="versionSummary" v-if="definition && !isNewMode" v-show="inspectorTarget.kind === 'versions'" :inert="inspectorTarget.kind !== 'versions' || undefined" :workflow-id="designer.savedMeta.value?.workflow_id ?? ''" :saved-version="designer.savedMeta.value?.version ?? null" :dirty="hasBlockingDraft || definition.workflow_id !== designer.savedMeta.value?.workflow_id || definition.kind !== designer.savedMeta.value?.kind" :active="rightOpen && inspectorTarget.kind === 'versions'" />
      <TaskRunPanel v-if="taskController.definition.value || inspectorTarget.kind === 'run'" v-show="inspectorTarget.kind === 'run'" :inert="inspectorTarget.kind !== 'run' || undefined" :controller="taskController" :audit="runAudit" :blocked="designer.publicationRefreshRequired.value || isDirty || isSaving || isValidating || edgeDraftBlocked || jsonInvalid || nodeJsonInvalid || metaInvalid || nodeFormInvalid" :current-definition="definition" :instances="visibleRunInstances" :instance-filter="instanceFilter" @all-instances="instanceFilter = null" @select-instance="selectRunInstance" />
      <section v-show="inspectorTarget.kind === 'edge'" :inert="inspectorTarget.kind !== 'edge' || undefined">
<ConditionEdgePanel v-if="selectedEdge" ref="edgePanel" :key="selectedEdgeId!" :revision="designer.revision.value" :edge="selectedEdge" :definition="definition ?? undefined" :catalog="catalog" :consumer="{ node_key: selectedEdge.source, field_path: ['edges', selectedEdgeId?.replace('v2-edge-', '') ?? '', 'condition'], phase: 'edge-condition', binding_mode: 'ref' }" :node-names="definition?.nodes.map(n => ({ key: n.key, name: nodeLabelOf(definition, n.key) })) ?? []" :readonly="topologyReadonly" @apply="applyEdgeDraft" />
        <button v-if="selectedEdge" class="app-btn app-btn--danger" :disabled="topologyReadonly || edgeDraftBlocked" @click="removeEdge">删除边</button>
        <button v-if="edgeDraftBlocked" class="app-btn app-btn--secondary" data-testid="edge-discard" @click="edgePanel?.discardDraft()">放弃未应用修改</button>
      </section>
      <section v-show="inspectorTarget.kind === 'properties'" :inert="inspectorTarget.kind !== 'properties' || undefined" data-workflow-draft data-testid="inspector-properties">
      <div class="designer-properties__meta">
        <label data-workflow-draft>工作流 ID <input data-testid="workflow-id-input" data-workflow-field-owner='{"nodeKey":"$workflow","fieldPath":["workflow_id"]}' :value="definition?.workflow_id ?? ''" :disabled="!isNewMode || !canEdit || isSaving" @input="onWorkflowIdInput" /></label>
        <label data-workflow-draft>入口节点
          <select data-testid="entry-point-select" data-workflow-field-owner='{"nodeKey":"$workflow","fieldPath":["entry_point"]}' :value="definition?.entry_point ?? ''" :disabled="!canEdit || !definition || isSaving" @change="onEntryPointChange">
            <option value="">选择入口节点</option>
            <option v-for="node in definition?.nodes ?? []" :key="node.key" :value="node.key">{{ nodeLabelOf(definition, node.key) }}</option>
          </select>
        </label>
      </div>
      <WorkflowMetaPanelV2 ref="metaPanel" v-if="definition" :key="isNewMode ? 'new-document' : `saved:${definition.workflow_id}`" :definition="definition" :issues="fieldIssues" :readonly="!canEdit || isSaving || jsonInvalid || nodeJsonInvalid" :kind-locked="!isNewMode" @patch="onMetaPatch" @draft-validity="onMetaValidity('workflow', $event)" />
      </section>
      <section v-show="inspectorTarget.kind === 'input' || inspectorTarget.kind === 'output'" :inert="!['input', 'output'].includes(inspectorTarget.kind) || undefined">
        <WorkflowIoPanel v-if="definition" ref="ioPanel" :key="definition.workflow_id" :slot="ioSlot" :definition="definition" :catalog="catalog" :readonly="!canEdit || isSaving || jsonInvalid || nodeJsonInvalid" @patch="onMetaPatch" @semantic-validity="outputSemanticInvalid = $event" @draft-validity="onMetaValidity('io', $event)" />
      </section>

      <section v-show="inspectorTarget.kind === 'node'" :inert="inspectorTarget.kind !== 'node' || undefined" data-workflow-draft data-testid="inspector-node" class="designer-inspector-node">
      <NodeConfigPanel v-if="selectedNode" :key="`${selectedNode.key}:${nodeEditorGeneration}`" :node="selectedNode" :contract-refresh-revision="contractRefreshRevision" :issues="selectedNodeIssues" :preview-node="previewDefinition?.nodes.find(node => node.key === selectedNode?.key)" :definition="definition ?? undefined" :catalog="catalog" :readonly="!canEdit || isSaving || nodeJsonInvalid || jsonInvalid" :active-tab="panelTab" :debug-available="!isNewMode" @update:active-tab="onPanelTab" @update:node="onNodePatch" @update:flow-outputs="onMetaPatch({ outputs: $event })" @remove-node="onRemoveNode" @draft-validity="onDraftValidity" @draft-change="onDraftChange" @debug="onOpenDebug">
        <template #debug>
          <NodeDebugPanel v-if="debugVisible && selectedNode && definition && !isNewMode" ref="debugPanel" :definition="definition" :node-key="selectedNode.key" :can-edit="canEdit" :draft-invalid="isSaving || jsonInvalid || nodeJsonInvalid || metaInvalid || nodeFormInvalid || edgeDraftBlocked" @close="closeDebug" @issue="onLocatedIssueClick($event)" />
        </template>
      </NodeConfigPanel>
      <button v-if="nodeConfigCloseBlocked && !legacyFormInvalid" type="button" class="app-btn app-btn--secondary" data-testid="keep-node-draft" @click="keepNodeDraft">保留草稿并关闭</button>
      <button v-if="nodeConfigCloseBlocked" type="button" class="app-btn app-btn--secondary" data-testid="discard-node-draft" @click="discardNodeDraft">放弃无效草稿</button>
      <button v-if="selectedNode" data-testid="node-advanced-json-button" class="app-btn app-btn--secondary" @click="nodeAdvancedJsonOpen = true">高级节点 JSON</button>
      <button type="button" class="app-btn app-btn--secondary" data-testid="node-config-close" :disabled="nodeConfigCloseBlocked" @click="onRequestCloseNodeDialog">关闭</button>
      </section>
      <section v-if="inspectorDecision" data-testid="inspector-draft-decision" role="dialog" aria-label="处理未提交草稿">
        <p>当前有未提交的修改。请选择继续编辑，或明确应用/放弃当前草稿。</p>
        <button data-testid="inspector-continue" class="app-btn app-btn--secondary" @click="finishInspectorDecision(false)">继续编辑</button>
        <button v-if="inspectorDecision.kind === 'node' && !legacyFormInvalid" data-testid="inspector-keep" class="app-btn app-btn--secondary" @click="keepInspectorDraft">保留草稿并继续</button>
        <button v-if="inspectorDecision.kind === 'edge' && !edgePanel?.invalid" data-testid="inspector-apply" class="app-btn app-btn--primary" @click="applyInspectorDecision">应用后切换</button>
        <button data-testid="inspector-discard" class="app-btn app-btn--danger" @click="discardInspectorDraft">放弃无效草稿</button>
      </section>
      <div v-show="inspectorTarget.kind === 'structure'" :inert="inspectorTarget.kind !== 'structure' || undefined">
      <details :open="issuesExpanded" class="designer-problem-details" @toggle="issuesExpanded = ($event.target as HTMLDetailsElement).open"><summary>问题与编辑状态</summary>
    <div v-if="fieldIssues.length || jsonInvalid || nodeJsonInvalid" data-testid="field-errors" class="designer-field-errors">
      <div v-if="jsonInvalid"><button class="app-btn app-btn--secondary" @click="openAdvancedJson">打开高级 JSON 修复</button>JSON 解析失败、嵌套结构不可编辑或不是完整 v2 定义；请修正原文。</div>
      <div v-if="nodeJsonInvalid">节点 JSON 结构无效或 key 无法原子改写；请修正原文</div>
      <button v-for="(issue, index) in fieldIssues" :key="index" class="designer-field-errors__item" @click="onLocatedIssueClick(issue)">
        {{ issue.field }}: {{ issue.message }}
      </button>
    </div>
    <p v-if="draftBlockers.length" data-testid="draft-blockers" role="status" class="designer-draft-blockers">编辑暂不可用：{{ draftBlockersText }}。处理完成后即可继续添加节点、连线或保存。</p>
        <p v-if="!fieldIssues.length && !jsonInvalid && !nodeJsonInvalid && !draftBlockers.length">暂无问题</p>
      </details>
      <div ref="topologyTarget" class="designer-topology-target" />
        <nav v-if="edges.length" class="designer-edge-list" aria-label="按声明顺序选择边">
          <strong>边 · 按声明顺序</strong>
          <ol>
            <li v-for="(edge, index) in edges" :key="edge.id">
              <button
                :data-testid="`edge-select-${edge.id}`"
                class="app-btn app-btn--secondary"
                :disabled="isSaving || !definition"
                :aria-current="selectedEdgeId === edge.id ? 'true' : undefined"
                @click="onSelectEdge(edge.id)"
              >
                {{ index + 1 }} · {{ nodeLabelOf(definition, edge.source) }} → {{ nodeLabelOf(definition, edge.target) }}
                · {{ edge.data?.edge.condition?.op ?? '无条件' }}
                <span v-if="edge.data?.edge.label != null"> · {{ edge.data.edge.label }}</span>
              </button>
            </li>
          </ol>
        </nav>

      <p v-if="!definition?.nodes.length">暂无节点，使用“添加节点”开始编排。</p>
      </div>
      </template>
      <template #bottom>
        <nav aria-label="底部检查视图" class="bottom-inspection-tabs">
          <button class="app-btn app-btn--secondary" data-testid="bottom-view-declarations" :aria-pressed="bottomView === 'declarations'" @click="bottomView = 'declarations'">声明</button>
          <button v-if="liveRunId" class="app-btn app-btn--secondary" data-testid="bottom-view-values" :aria-pressed="bottomView === 'values'" @click="bottomView = 'values'">运行值</button>
          <button v-if="liveRunId" class="app-btn app-btn--secondary" data-testid="bottom-view-instances" :aria-pressed="bottomView === 'instances'" @click="bottomView = 'instances'">运行实例</button>
        </nav>
        <VariableInspector v-if="definition" v-show="bottomView !== 'instances'" :inert="bottomView === 'instances' || undefined" :definition="definition" :catalog="catalog" :descriptors="descriptorState.collection.value" :view="bottomView === 'values' ? 'values' : 'declarations'" :target="inspectionTarget" :detail="runAudit.detail.value" :current-revision="designer.revision.value" :catalog-usable="!!catalog && !jsonInvalid && !nodeJsonInvalid && !metaInvalid && !nodeFormInvalid && !edgeDraftBlocked" />
    <WorkflowRunOverlay v-if="liveRunId && definition" v-show="bottomView === 'instances'" :inert="bottomView !== 'instances' || undefined" :run-id="liveRunId" :audit="runAudit" :instances="runInstances" :live-version="liveVersion" :live-active="liveActive" :selected-instance="runAudit.selectedInstance.value" :node-names="Object.fromEntries(definition.nodes.map(node => [node.key, nodeLabelOf(definition, node.key)]))" @select-instance="selectRunInstance" />
      </template>
    </WorkflowWorkspace>
    <WorkflowAdvancedJsonDialog :open="advancedJsonOpen" :text="jsonText" :invalid="jsonInvalid" :readonly="!canEdit || isSaving || designer.publicationRefreshRequired.value" @request-close="advancedJsonOpen = false" @restore-focus="restoreAdvancedFocus" @input="onDocumentInput" @draft-input="onDraftInputCapture" @draft-change="onDraftInputCapture">
      <details v-if="previewDefinition"><summary>预检规范化副本（未保存）</summary><pre>{{ JSON.stringify(previewDefinition, null, 2) }}</pre><pre>{{ JSON.stringify(previewWarnings, null, 2) }}</pre></details>
    </WorkflowAdvancedJsonDialog>
    <NodeAdvancedJsonDialog v-if="selectedNode" :open="nodeAdvancedJsonOpen" :text="selectedNodeText" :invalid="nodeJsonInvalid" :title="`高级 JSON · ${nodeLabelOf(definition, selectedNode.key)}`" :readonly="!canEdit || isSaving || designer.publicationRefreshRequired.value" @input="onNodeInput" @request-close="nodeAdvancedJsonOpen = false" @restore-focus="restoreNodeAdvancedFocus" @draft-input="onDraftInputCapture" @draft-change="onDraftInputCapture" />
    <WorkflowSnippetDialog v-if="snippet.visible.value" :state="snippet" :node-names="definition ? Object.fromEntries(definition.nodes.map(node => [node.key, nodeLabelOf(definition, node.key)])) : null" />

    <CanvasContextMenu :visible="menuVisible" :x="menuX" :y="menuY" :items="menuItems" @action="onMenuAction" @close="closeContextMenu" />
    <p v-if="adjustLoopKey" role="status" class="designer-draft-blockers">正在调整 {{ nodeLabelOf(definition, adjustLoopKey) }} 的成员；拖入或移出会先预览。<button class="app-btn app-btn--secondary" :disabled="!!pendingMembership" @click="adjustLoopKey = null">结束调整</button></p>
    <LoopMembershipDialog :preview="pendingMembership" :readonly="topologyReadonly" @confirm="confirmMembership" @cancel="cancelMembership" />
    <NodeAddPreview :proposal="pendingAdd" :readonly="topologyReadonly" @confirm="confirmAdjacentAdd" @cancel="pendingAdd = null" />
    <NodePickerDialog @visibility-change="pickerOpen = $event" ref="nodePicker" :workflow-kind="definition?.kind ?? 'task'" :types-ready="descriptorState.authoritative.value" :available-types="descriptorState.descriptors.value.map(item => item.type)" @pick="onAddNode" />
    <section v-if="pendingDeletion" data-testid="loop-deletion-choice" role="dialog" aria-label="删除 Loop" class="designer-draft-blockers">
      <p>删除 Loop 时如何处理成员节点？</p>
      <button type="button" class="app-btn app-btn--secondary" data-testid="loop-delete-keep" @click="chooseLoopDeletion('keep-members')">保留成员</button>
      <button type="button" class="app-btn app-btn--danger" data-testid="loop-delete-members" @click="chooseLoopDeletion('delete-members')">同时删除成员</button>
      <button type="button" class="app-btn app-btn--secondary" data-testid="loop-delete-cancel" @click="cancelNodeDeletion">取消</button>
    </section>
    <p v-if="definition && !definition.nodes.some(node => node.key === definition?.entry_point)" data-testid="entry-point-required" role="status" class="designer-draft-blockers">请选择入口节点。<button type="button" class="app-btn app-btn--secondary" @click="requestInspector({ kind: 'properties' })">选择入口</button></p>
    <p v-if="deletionIssues.length" data-testid="deletion-issues" role="status" class="designer-draft-blockers">以下引用仍保留，请修复：{{ deletionIssues.join('；') }}</p>
    <DslPreviewDialog ref="dslPreview" :json="jsonText" :filename="`${definition?.workflow_id || 'workflow'}.json`" />
    <DslImportDialog ref="dslImport" @import="onImportDsl" />
    <WorkflowSecretsDialog ref="secretsDialog" :secrets="definition?.secrets ?? {}" :readonly="!canEdit || isSaving || designer.publicationRefreshRequired.value" @patch="value => onMetaPatch({ secrets: value })" />

  </div>
</template>

<style scoped>
.workflow-designer-view :deep([data-issue-focused]) { outline: 2px solid var(--color-danger-600); outline-offset: 2px; }
.workflow-designer-view { display: flex; flex-direction: column; flex: 1; min-width: 0; min-height: 0; overflow: hidden; background: var(--color-bg-surface); }
.designer-toolbar { display: flex; align-items: center; gap: 16px; padding: 8px 16px; border-bottom: 1px solid var(--color-border-default); }
.designer-toolbar [data-testid="designer-save-state"] { font-size: 12px; color: var(--color-text-secondary); white-space: nowrap; }
.designer-toolbar .is-dirty { color: var(--color-warning-600); }
.designer-toolbar__actions { display: flex; align-items: center; gap: 8px; margin-left: auto; }
.designer-properties__meta { display: flex; align-items: center; gap: 16px; }
.designer-properties__meta label { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--color-text-secondary); }
.designer-properties__meta input, .designer-properties__meta select { padding: 4px 8px; border: 1px solid var(--color-border-control); border-radius: var(--radius-md); }
.designer-toolbar__btn { padding: 4px 12px; border: 1px solid var(--color-border-default); border-radius: var(--radius-md); background: var(--color-bg-surface); cursor: pointer; }
.designer-toolbar__btn:disabled { opacity: .5; cursor: not-allowed; }
.designer-toolbar__save { border-color: var(--color-primary-500); background: var(--color-primary-500); color: var(--color-text-on-solid); }
.designer-toolbar__save:disabled { border-color: var(--color-border-default); background: var(--color-bg-subtle); color: var(--color-text-tertiary); }
.designer-field-errors { padding: 6px 16px; background: var(--el-color-danger-light-9); color: var(--color-danger-600); }
.designer-field-errors__item { display: block; border: 0; background: none; color: inherit; cursor: pointer; text-align: left; }
.designer-draft-blockers { position: relative; margin: 0; padding: 6px 16px; font-size: 12px; background: var(--color-bg-subtle); color: var(--color-text-secondary); border-bottom: 1px solid var(--color-border-default); }
.designer-edge-list { max-height: 200px; overflow-y: auto; font-size: 12px; margin-bottom: 12px; }
.designer-edge-list ol { list-style: none; padding: 0; }
.designer-edge-list button { width: 100%; text-align: left; margin-bottom: 4px; }
.designer-node-json { width: 100%; min-height: 180px; margin-top: 12px; resize: vertical; font-family: monospace; font-size: 12px; }
</style>

<style scoped>
.designer-toolbar { position: relative; flex-wrap: wrap; gap: 8px; padding: 8px 12px; }
.designer-toolbar__actions { gap: 6px; margin-left: auto; }
.designer-toolbar__actions > .app-btn, .designer-toolbar__btn { white-space: nowrap; }
.designer-advanced { position: relative; font-size: 12px; }
.designer-advanced > summary { cursor: pointer; padding: 6px 10px; border: 1px solid var(--color-border-control); border-radius: var(--radius-md); white-space: nowrap; }
.designer-advanced__menu { position: absolute; z-index: 40; top: calc(100% + 6px); right: 0; width: 220px; max-height: 60dvh; overflow: auto; padding: 8px; border: 1px solid var(--color-border-default); border-radius: var(--radius-md); background: var(--color-bg-raised); box-shadow: var(--shadow-md); display: flex; flex-direction: column; gap: 6px; }
.designer-advanced__menu button { text-align: left; }
.designer-problems { flex-shrink: 0; text-align: left; border: 0; padding: 4px 12px; background: var(--color-danger-50); color: var(--color-danger-600); cursor: pointer; }
.designer-problem-details { font-size: 12px; margin-bottom: 12px; }
.designer-topology-target { margin-bottom: 12px; }
.designer-problem-details .designer-field-errors { padding: 6px; overflow-wrap: anywhere; }
.designer-problem-details .designer-draft-blockers { padding: 6px; overflow-wrap: anywhere; }
@media (max-width: 1100px) {
  .designer-toolbar__actions { flex-wrap: wrap; margin-left: 0; }
  .designer-advanced { position: static; }
  .designer-advanced__menu { left: 12px; right: 12px; top: 100%; width: auto; }
}
</style>

<style scoped>
:deep(.workspace-right input:not([type="checkbox"]):not([type="radio"])), :deep(.workspace-right select), :deep(.workspace-right textarea) { box-sizing: border-box; width: 100%; min-width: 0; max-width: 100%; min-height: 36px; padding: 6px 8px; font-size: 14px; color: var(--color-text-primary); background: var(--color-bg-surface); border: 1px solid var(--color-border-control); border-radius: var(--radius-md); }
:deep(.workspace-right label) { min-width: 0; gap: 4px; overflow-wrap: anywhere; }
:deep(.workspace-right fieldset) { min-width: 0; }
:deep(.workspace-right .field-def-editor__row > label) { flex: 1 1 130px; }
:deep(.workspace-right .field-def-editor__children) { box-sizing: border-box; min-width: 0; margin-left: 0; padding-left: 10px; }
:deep(.workspace-right pre) { white-space: pre-wrap; overflow-wrap: anywhere; }
.designer-inspector-node { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
</style>

<style scoped>
:deep(.workspace-right .bound-value-field__title) { flex-direction: column; align-items: stretch; font-size: 14px; }
:deep(.workspace-right .bound-value-field__title > span) { font-size: 12px; color: var(--color-text-secondary); }
[data-testid="inspector-draft-decision"] { padding: 12px; border: 1px solid var(--color-border-default); border-radius: var(--radius-md); background: var(--color-bg-raised); }
[data-testid="inspector-draft-decision"] button { margin: 4px; }
</style>
