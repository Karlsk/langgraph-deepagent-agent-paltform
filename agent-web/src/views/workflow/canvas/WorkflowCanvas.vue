<script setup lang="ts">
import { computed, markRaw, onBeforeUnmount, onMounted, ref, shallowRef, useId, watch } from 'vue'
import { VueFlow, useVueFlow } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import { MiniMap } from '@vue-flow/minimap'
import type { Node, Edge, Connection, NodeMouseEvent, EdgeMouseEvent, NodeChange, EdgeChange, VueFlowStore } from '@vue-flow/core'
import { cloneV2Value } from '@/workflow/v2Model'
import { isIoNodeId, isNoteNodeId } from '@/workflow/v2IoNodes'
import type { CanvasExecution } from '@/workflow/v2RunOverlay'
import LoopContainerNode from './LoopContainerNode.vue'
import WorkflowNode from './WorkflowNode.vue'
import EndNode from './EndNode.vue'
import PseudoIoNode from './PseudoIoNode.vue'
import NoteNode from './NoteNode.vue'

interface Props {
  topologyTarget?: HTMLElement | null
  nodes: Node[]
  edges: Edge[]
  executions?: CanvasExecution[]
  selectedExecutionKey?: string | null
  readonly?: boolean
  adjustLoopKey?: string | null
}

const props = withDefaults(defineProps<Props>(), {
  readonly: false,
})
const measurementRevision = ref(0)
let removalPending = false
const flowId = `workflow-canvas-${useId()}`
const flow = shallowRef<VueFlowStore | null>(useVueFlow(flowId))
const interactive = computed(() => flow.value?.nodesDraggable.value ?? !props.readonly)
function toggleInteraction(): void { if (!props.readonly) flow.value?.setInteractive(!interactive.value) }
const localNodes = shallowRef<Node[]>(cloneV2Value(props.nodes))
const localEdges = shallowRef<Edge[]>(cloneV2Value(props.edges))
watch(() => props.nodes, (value) => { if (dragOrigin) cancelDrag(); localNodes.value = cloneV2Value(value) })
watch(() => props.readonly, value => { if (value && dragOrigin) cancelDrag() })
watch(() => props.edges, (value) => { localEdges.value = cloneV2Value(value) })

const emit = defineEmits<{
  'update:nodes': [nodes: Node[]]
  'update:edges': [edges: Edge[]]
  'selection-change': [keys: string[]]
  'select-node': [id: string | null]
  'select-execution': [key: string]
  'select-edge': [id: string]
  'adjust-loop': [key: string]
  'adjacent-add': [payload: { source: string; position: { x: number; y: number } }]
  'connect': [edge: { source: string; target: string }]
  'remove-node': [id: string]
  'delete-nodes': [ids: string[]]
  'remove-edge': [id: string]
  'pane-context-menu': [payload: { clientX: number; clientY: number; flowPosition: { x: number; y: number } }]
  'node-context-menu': [payload: { clientX: number; clientY: number; flowPosition: { x: number; y: number }; nodeId: string }]
}>()

watch(() => flow.value?.getSelectedNodes.value.map(node => node.id) ?? [], (keys) => {
  emit('selection-change', keys.filter(key => key !== 'END' && !isIoNodeId(key) && !isNoteNodeId(key) && props.nodes.some(node => node.id === key)))
}, { flush: 'sync' })
function getAnchor(): { x: number; y: number } {
  if (!flow.value) return { x: 0, y: 0 }
  const { width, height } = flow.value.dimensions.value
  return flow.value.project({ x: width / 2, y: height / 2 })
}
function getFlowPosition(clientX: number, clientY: number): { x: number; y: number } {
  if (!flow.value?.viewportHelper.value.viewportInitialized) return { x: 0, y: 0 }
  const converted = flow.value?.screenToFlowCoordinate({ x: clientX, y: clientY })
  return converted && Number.isFinite(converted.x) && Number.isFinite(converted.y) ? converted : { x: 0, y: 0 }
}
function focusNode(key: string, select = true): void {
  const node = flow.value?.findNode(key)
  if (!node || !flow.value) return
  if (select) flow.value.addSelectedNodes([node])
  void flow.value.fitView({ nodes: [key], maxZoom: 1, padding: 0.5, duration: 150 })
}
function resetPreview(): void {
  localNodes.value = cloneV2Value(props.nodes)
  flow.value?.applyNodeChanges(props.nodes.map(node => ({ id: node.id, type: 'position', from: { ...node.position }, position: { ...node.position }, dragging: false })))
}
function getLoopBounds(key: string) {
  const node = props.nodes.find(item => item.id === key)
  return node?.data?.loopBounds ? { x: node.position.x, y: node.position.y, ...measuredLoopBounds(node) } : null
}
defineExpose({ getAnchor, getFlowPosition, focusNode, resetPreview, getLoopBounds })

const loops = computed(() => props.nodes.filter(n => n.data?.node?.type === 'loop').map(n => {
  const body: string[] = Array.isArray(n.data.node.config.body) ? n.data.node.config.body.filter((k: unknown): k is string => typeof k === 'string') : []
  const internal = props.edges.filter(e => body.includes(e.source) && body.includes(e.target))
  const entrances = body.filter(k => !internal.some(e => e.target === k))
  const exits = body.filter(k => !internal.some(e => e.source === k))
  const fanout = body.some(k => internal.filter(e => e.source === k && !e.data?.edge?.condition).length > 1)
  const nested = body.some(k => props.nodes.some(node => node.id === k && node.data?.node?.type === 'loop'))
  const crossing = props.edges.some(e => body.includes(e.source) !== body.includes(e.target))
  return { key: n.id, label: n.data.node.name || n.id, body, entrances, exits, fanout, nested, crossing }
}))
const nameOf = (id: string): string => props.nodes.find(node => node.id === id)?.data?.node?.name || id
const branches = computed(() => props.nodes.filter(n => props.edges.filter(e => e.source === n.id && !e.data?.edge?.condition).length > 1).map(n => n.id))
const joins = computed(() => props.nodes.filter(n => new Set(props.edges.filter(e => e.target === n.id).map(e => e.source)).size > 1).map(n => n.id))
function measuredLoopBounds(node: Node): { width: number; height: number } {
  void measurementRevision.value
  const origin = props.nodes.find(item => item.id === node.id) ?? node
  const body: unknown[] = Array.isArray(node.data?.node?.config.body) ? node.data.node.config.body : []
  let width = node.data?.loopBounds?.width ?? 260; let height = node.data?.loopBounds?.height ?? 180
  for (const key of body) {
    if (typeof key !== 'string') continue
    const member = props.nodes.find(item => item.id === key)
    const dimensions = flow.value?.findNode(key)?.dimensions
    if (member) { width = Math.max(width, member.position.x - origin.position.x + (dimensions?.width || 180) + 30); height = Math.max(height, member.position.y - origin.position.y + (dimensions?.height || 100) + 30) }
  }
  return { width, height }
}
const displayNodes = computed(() => localNodes.value.map(node => ({ ...node, data: {
  ...node.data,
  ...(node.data?.node?.type === 'loop' ? { loopBounds: measuredLoopBounds(node), adjusting: props.adjustLoopKey === node.id, onAdjust: props.readonly ? undefined : () => emit('adjust-loop', node.id) } : {}),
  ...(node.data?.node ? { executionInstances: props.executions?.filter(instance => instance.canvas_key === node.id) ?? [],
  onSelectExecution: () => emit('select-execution', node.id),
  executionSelected: props.selectedExecutionKey === node.id } : {}),
  ...(node.data?.node && !props.readonly && node.id !== 'END' && !isIoNodeId(node.id) && !isNoteNodeId(node.id) ? { onAdd: () => emit('adjacent-add', { source: node.id, position: { x: node.position.x + 240, y: node.position.y } }) } : node.data?.node ? { onAdd: undefined } : {}),
} })))
const nodeTypes = {
  workflow: markRaw(WorkflowNode),
  loop: markRaw(LoopContainerNode),
  end: markRaw(EndNode),
  pseudo: markRaw(PseudoIoNode),
  note: markRaw(NoteNode),
} as any

function onConnect(connection: Connection) {
  if (props.readonly) return
  emit('connect', { source: connection.source, target: connection.target })
}

function onNodeClick(nodeMouseEvent: NodeMouseEvent) {
  if (nodeMouseEvent.event.ctrlKey || nodeMouseEvent.event.metaKey) return
  emit('select-node', nodeMouseEvent.node.id)
}

function onEdgeClick(event: EdgeMouseEvent): void { emit('select-edge', event.edge.id) }

function onPaneClick() {
  emit('select-node', null)
}

function onPaneContextMenu(event: MouseEvent) {
  // vue-flow 不抑制浏览器原生菜单，必须手动阻止。
  event.preventDefault()
  emit('pane-context-menu', { clientX: event.clientX, clientY: event.clientY, flowPosition: getFlowPosition(event.clientX, event.clientY) })
}

function onNodeContextMenu(event: NodeMouseEvent) {
  const source = event.event
  // NodeMouseEvent.event 是 MouseEvent | TouchEvent 联合；右键场景只关心鼠标坐标。
  const clientX = 'clientX' in source ? source.clientX : 0
  const clientY = 'clientY' in source ? source.clientY : 0
  source.preventDefault()
  emit('node-context-menu', {
    clientX,
    clientY,
    flowPosition: getFlowPosition(clientX, clientY),
    nodeId: event.node.id,
  })
}

function onNodesUpdate(nodes: Node[]): void {
  if (!props.readonly) emit('update:nodes', cloneV2Value(nodes))
}

function onEdgesUpdate(edges: Edge[]): void {
  if (!props.readonly) emit('update:edges', cloneV2Value(edges))
}

let dragOrigin: Node[] | null = null
let dragCancelled = false
function startDrag(): void {
  if (props.readonly || dragOrigin) return
  dragOrigin = cloneV2Value(props.nodes)
  dragCancelled = false
}
function positionsChanged(before: Node[], after: Node[]): boolean {
  return before.length !== after.length || after.some(node => {
    const original = before.find(item => item.id === node.id)
    return !original || original.position.x !== node.position.x || original.position.y !== node.position.y
  })
}
function finishDrag(): void {
  if (dragCancelled) { dragCancelled = false; return }
  if (!dragOrigin) return
  const origin = dragOrigin
  dragOrigin = null
  if (!props.readonly && positionsChanged(origin, localNodes.value)) onNodesUpdate(localNodes.value)
}
function cancelDrag(): void {
  if (!dragOrigin) return
  dragOrigin = null
  dragCancelled = true
  localNodes.value = cloneV2Value(props.nodes)
  flow.value?.applyNodeChanges(props.nodes.map(node => ({ id: node.id, type: 'position', from: { ...node.position }, position: { ...node.position }, dragging: false })))
}
function cancelKey(event: KeyboardEvent): void { if (event.key === 'Escape') cancelDrag() }
onMounted(() => { document.addEventListener('keydown', cancelKey); document.addEventListener('touchcancel', cancelDrag); document.addEventListener('pointercancel', cancelDrag) })
onBeforeUnmount(() => { document.removeEventListener('keydown', cancelKey); document.removeEventListener('touchcancel', cancelDrag); document.removeEventListener('pointercancel', cancelDrag) })
function onNodesChange(changes: NodeChange[]): void {
  flow.value?.applyNodeChanges(changes.filter(change => change.type === 'dimensions'))
  if (changes.some(change => change.type === 'dimensions')) measurementRevision.value++
  if (props.readonly) return
  const positions = changes.filter(change => change.type === 'position')
  if (dragCancelled && positions.length) {
    if (positions.some(change => change.dragging === false)) dragCancelled = false
    return
  }
  if (positions.some(change => change.dragging === true) && !dragOrigin) startDrag()
  flow.value?.applyNodeChanges(changes.filter(change => change.type !== 'remove' && change.type !== 'dimensions'))
  if (!changes.some(change => ['position', 'add', 'remove', 'replace'].includes(change.type))) return
  const removed = changes.flatMap(change => change.type === 'remove' ? [change.id] : [])
  if (removed.length) { removalPending = true; emit('delete-nodes', removed); queueMicrotask(() => { removalPending = false }); return }
  let next = cloneV2Value(localNodes.value)
  for (const change of changes) {
    if (change.type === 'position' && change.position) next = next.map(node => node.id === change.id ? { ...node, position: { ...change.position! } } : node)
    else if (change.type === 'add') next.push(cloneV2Value(change.item))
  }
  const origin = dragOrigin ?? props.nodes
  for (const change of positions) {
    const loop = origin.find(node => node.id === change.id && node.data?.node?.type === 'loop')
    if (!loop || !change.position || !Array.isArray(loop.data.node.config.body)) continue
    const delta = { x: change.position.x - loop.position.x, y: change.position.y - loop.position.y }
    const body = new Set(loop.data.node.config.body)
    next = next.map(node => { const previous = origin.find(item => item.id === node.id); return previous && body.has(node.id) ? { ...node, position: { x: previous.position.x + delta.x, y: previous.position.y + delta.y } } : node })
    flow.value?.applyNodeChanges(next.filter(node => body.has(node.id)).map(node => ({ id: node.id, type: 'position', from: { ...node.position }, position: { ...node.position }, dragging: change.dragging })))
  }
  localNodes.value = next
  if (dragOrigin) {
    if (positions.some(change => change.dragging === false)) finishDrag()
    return
  }
  if (positionsChanged(props.nodes, next)) onNodesUpdate(next)
}

function onEdgesChange(changes: EdgeChange[]): void {
  if (props.readonly || removalPending) return
  flow.value?.applyEdgeChanges(changes)
  if (!changes.some(change => ['add', 'remove', 'replace'].includes(change.type))) return
  let next = cloneV2Value(props.edges)
  for (const change of changes) {
    if (change.type === 'add') next.push(cloneV2Value(change.item))
    else if (change.type === 'remove') next = next.filter((edge) => edge.id !== change.id)
  }
  onEdgesUpdate(next)
}
</script>

<template>
  <div class="workflow-canvas">
    <Teleport :to="topologyTarget ?? 'body'" :disabled="!topologyTarget">
    <aside class="workflow-canvas__topology" :class="{ 'is-docked': !!topologyTarget }">
      <slot name="branches" />
      <p v-if="branches.length">fan-out：{{ branches.map(nameOf).join(', ') }}；实际汇合由服务端校验</p>
      <p v-if="joins.length">汇合候选：{{ joins.map(nameOf).join(', ') }}</p>
      <div v-for="loop in loops" :key="loop.key" :data-testid="`loop-boundary-${loop.key}`">
        <strong>{{ loop.label }} · body 边界</strong> 成员：{{ loop.body.map(nameOf).join(', ') }}；入口：{{ loop.entrances.map(nameOf).join(', ') }}；末节点：{{ loop.exits.map(nameOf).join(', ') }}
        <p v-if="loop.fanout" role="alert">LOOP_BODY_FANOUT：当前不支持 body 并行分支，不能发布。</p>
        <p v-if="loop.nested" role="alert">LOOP_NESTING_FORBIDDEN：当前不支持同图嵌套 loop。</p>
        <p v-if="loop.crossing" role="alert">LOOP_BODY_INVALID：body 边不能跨边界。</p>
      </div>
      <p v-if="loops.length">body 成员由显式列表决定，位置不改变边界；拓扑有效性以服务端预检为准。</p>
    </aside>
    </Teleport>
    <VueFlow
      :id="flowId"
      @init="flow = $event"
      :multi-selection-key-code="['Control', 'Meta']"
      :delete-key-code="null"
      :apply-default="false"
      :elevate-nodes-on-select="false"
      :nodes="displayNodes"
      :edges="localEdges"
      :node-types="nodeTypes"
      :nodes-draggable="!props.readonly"
      :connectable="!props.readonly"
      :elements-selectable="!props.readonly"
      @connect="onConnect"
      @node-click="onNodeClick"
      @edge-click="onEdgeClick"
      @pane-click="onPaneClick"
      @pane-context-menu="onPaneContextMenu"
      @node-context-menu="onNodeContextMenu"
      @node-drag-start="startDrag"
      @node-drag-stop="finishDrag"
      @selection-drag-start="startDrag"
      @selection-drag-stop="finishDrag"
      @nodes-change="onNodesChange"
      @edges-change="onEdgesChange"
    >
      <Background color="var(--color-border-control)" />
      <Controls>
        <template #icon-zoom-in><span aria-hidden="true">＋</span><span class="canvas-control-label">放大</span></template>
        <template #icon-zoom-out><span aria-hidden="true">−</span><span class="canvas-control-label">缩小</span></template>
        <template #icon-fit-view><span aria-hidden="true">⛶</span><span class="canvas-control-label">适应画布</span></template>
        <template #control-interactive><button type="button" class="vue-flow__controls-button" data-testid="canvas-interaction" :disabled="readonly" :aria-label="interactive ? '锁定画布' : '解锁画布'" :title="interactive ? '锁定画布' : '解锁画布'" @click="toggleInteraction">{{ interactive ? '🔓' : '🔒' }}</button></template>
      </Controls>
      <MiniMap node-color="var(--color-border-control)" node-stroke-color="var(--color-text-secondary)" mask-color="var(--color-minimap-mask)" mask-stroke-color="var(--color-primary-500)" />
    </VueFlow>
  </div>
</template>

<style scoped>
.workflow-canvas__topology { flex: 0 1 auto; max-height: 40%; overflow: auto; font-size: 12px; padding: 8px; border-bottom: 1px solid var(--color-border-default); }
.workflow-canvas {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  width: 100%;
  height: 100%;
  background: var(--color-canvas-bg);
}
.workflow-canvas :deep(.vue-flow) {
  flex: 1;
  min-height: 0;
  height: auto;
}
</style>

<style scoped>
.workflow-canvas__topology.is-docked { max-height: none; padding: 0; border: 0; }
</style>

<style scoped>
.workflow-canvas :deep(.vue-flow__controls) { display: flex; flex-direction: column; }
.workflow-canvas :deep(.vue-flow__controls-button) { box-sizing: border-box; display: flex; justify-content: center; align-items: center; width: 28px; height: 28px; padding: 4px; border: 0; border-bottom: 1px solid var(--color-border-default); font-size: 16px; cursor: pointer; }
.workflow-canvas :deep(.vue-flow__controls-button:disabled) { opacity: 0.5; cursor: not-allowed; }
.canvas-control-label { position: absolute; width: 1px; height: 1px; padding: 0; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
</style>
