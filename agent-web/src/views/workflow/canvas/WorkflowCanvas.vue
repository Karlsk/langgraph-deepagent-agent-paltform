<script setup lang="ts">
import { markRaw, shallowRef, watch } from 'vue'
import { VueFlow } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import { MiniMap } from '@vue-flow/minimap'
import type { Node, Edge, Connection, NodeMouseEvent, NodeChange, EdgeChange } from '@vue-flow/core'
import { cloneV2Value } from '@/workflow/v2Model'
import WorkflowNode from './WorkflowNode.vue'
import EndNode from './EndNode.vue'

interface Props {
  nodes: Node[]
  edges: Edge[]
  readonly?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  readonly: false,
})
const localNodes = shallowRef<Node[]>(cloneV2Value(props.nodes))
const localEdges = shallowRef<Edge[]>(cloneV2Value(props.edges))
watch(() => props.nodes, (value) => { localNodes.value = cloneV2Value(value) })
watch(() => props.edges, (value) => { localEdges.value = cloneV2Value(value) })

const emit = defineEmits<{
  'update:nodes': [nodes: Node[]]
  'update:edges': [edges: Edge[]]
  'select-node': [id: string | null]
  'connect': [edge: { source: string; target: string }]
  'remove-node': [id: string]
  'remove-edge': [id: string]
}>()

const nodeTypes = {
  workflow: markRaw(WorkflowNode),
  end: markRaw(EndNode),
} as any

function onConnect(connection: Connection) {
  emit('connect', { source: connection.source, target: connection.target })
}

function onNodeClick(nodeMouseEvent: NodeMouseEvent) {
  emit('select-node', nodeMouseEvent.node.id)
}

function onPaneClick() {
  emit('select-node', null)
}

function onNodesUpdate(nodes: Node[]): void {
  if (!props.readonly) emit('update:nodes', cloneV2Value(nodes))
}

function onEdgesUpdate(edges: Edge[]): void {
  if (!props.readonly) emit('update:edges', cloneV2Value(edges))
}

function onNodesChange(changes: NodeChange[]): void {
  if (props.readonly || !changes.some((change) => ['position', 'add', 'remove', 'replace'].includes(change.type))) return
  let next = cloneV2Value(props.nodes)
  for (const change of changes) {
    if (change.type === 'position' && change.position) {
      next = next.map((node) => node.id === change.id ? { ...node, position: { ...change.position! } } : node)
    } else if (change.type === 'add') {
      next.push(cloneV2Value(change.item))
    } else if (change.type === 'remove') {
      next = next.filter((node) => node.id !== change.id)
    }
  }
  onNodesUpdate(next)
}

function onEdgesChange(changes: EdgeChange[]): void {
  if (props.readonly || !changes.some((change) => ['add', 'remove', 'replace'].includes(change.type))) return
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
    <VueFlow
      :nodes="localNodes"
      :edges="localEdges"
      :node-types="nodeTypes"
      :nodes-draggable="!props.readonly"
      :connectable="!props.readonly"
      :elements-selectable="!props.readonly"
      @connect="onConnect"
      @node-click="onNodeClick"
      @pane-click="onPaneClick"
      @nodes-change="onNodesChange"
      @edges-change="onEdgesChange"
    >
      <Background />
      <Controls />
      <MiniMap />
    </VueFlow>
  </div>
</template>

<style scoped>
.workflow-canvas {
  width: 100%;
  height: 100%;
  background: var(--color-canvas-bg);
}
</style>
