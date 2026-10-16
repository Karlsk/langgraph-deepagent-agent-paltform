<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { getWorkflowRun, getWorkflowRunTree } from '@/api/workflow'
import { projectAuditInstances, type CanvasExecution } from '@/workflow/v2RunOverlay'
const props = withDefaults(defineProps<{ workflowId: string; runId: string; liveInstances?: CanvasExecution[]; liveVersion?: number | null; liveActive?: boolean; nodeNames?: Record<string, string> | null }>(), { liveInstances: () => [], liveVersion: null, liveActive: false, nodeNames: null })
const emit = defineEmits<{ 'select-node': [key: string]; loaded: [instances: CanvasExecution[]] }>()
const nameOf = (key: string | null): string => (key !== null && props.nodeNames?.[key]) || key || '—'
const instances = ref<CanvasExecution[]>([])
const auditVersion = ref<number | null>(null)
const loading = ref(false)
const error = ref('')
let generation = 0
watch([() => props.workflowId, () => props.runId], () => { generation++; auditVersion.value = null; instances.value = []; error.value = ''; loading.value = false })
async function load(): Promise<void> {
  if (loading.value) return
  const current = generation
  loading.value = true
  error.value = ''
  try {
    const tree = await getWorkflowRunTree(props.workflowId, props.runId)
    const details = await Promise.all(tree.map(run => getWorkflowRun(run.workflow_id, run.run_id)))
    if (current === generation) {
      auditVersion.value = tree.find(run => run.run_id === props.runId)?.workflow_version ?? null
      instances.value = projectAuditInstances(props.runId, tree, details.flatMap(detail => detail.nodes ?? []))
      emit('loaded', instances.value)
    }
  } catch { if (current === generation) error.value = '无法读取节点审计，请重试。' }
  finally { if (current === generation) loading.value = false }
}
onBeforeUnmount(() => { generation++ })
</script>
<template>
  <aside class="run-overlay" aria-label="画布运行实例">
    <p v-if="liveInstances?.length || liveActive">实时过程 · {{ runId }} · v{{ liveVersion ?? '—' }} · {{ liveActive ? '运行中' : '已停止交付' }}</p>
    <ul v-if="liveInstances?.length" data-testid="live-instances"><li v-for="instance in liveInstances" :key="instance.instance_id">
      <button data-testid="live-instance" :data-instance-id="instance.instance_id" :disabled="!instance.canvas_key" @click="instance.canvas_key && emit('select-node', instance.canvas_key)">
        {{ nameOf(instance.node_key) }} · {{ instance.status }} · {{ instance.run_id }} / {{ instance.execution_id }}
        <span v-if="instance.iteration_index !== null"> · 轮次 {{ instance.iteration_index }}</span>
        <span v-if="instance.parent_run_id"> · 子流 {{ instance.parent_run_id }} / {{ nameOf(instance.parent_node_key) }}</span>
        <span v-if="instance.sub_run_id"> → {{ instance.sub_run_id }}</span>
        <span v-if="instance.duration_ms !== undefined"> · {{ instance.duration_ms }} ms</span>
        <pre v-if="instance.outputs">{{ JSON.stringify(instance.outputs, null, 2) }}</pre>
        <span v-if="instance.error">{{ instance.error }}</span>
      </button>
    </li></ul>
    <p>只读审计 · {{ runId }} · v{{ auditVersion ?? '—' }} · 点击实例定位图节点；非实时状态。</p>
    <button class="app-btn app-btn--secondary" data-testid="load-overlay" :disabled="loading" @click="load">读取完成态</button>
    <p v-if="error" role="alert">{{ error }}</p>
    <ul><li v-for="instance in instances" :key="instance.instance_id">
      <button data-testid="audit-instance" :data-instance-id="instance.instance_id" :disabled="!instance.canvas_key" @click="instance.canvas_key && emit('select-node', instance.canvas_key)">
        {{ nameOf(instance.node_key) }} · {{ instance.status }} · {{ instance.run_id }} / {{ instance.execution_id }}
        <span v-if="instance.iteration_index !== null"> · 轮次 {{ instance.iteration_index }}</span>
        <span v-if="instance.parent_run_id"> · 子流 {{ instance.parent_run_id }} / {{ nameOf(instance.parent_node_key) }}</span>
        <span v-if="instance.sub_run_id"> → {{ instance.sub_run_id }}</span>
      </button>
    </li></ul>
  </aside>
</template>
<style scoped>
.run-overlay { max-height: 220px; overflow: auto; padding: 8px; font-size: 12px; border-bottom: 1px solid var(--color-border-default); }
.run-overlay button { cursor: pointer; color: var(--color-text-primary); background: var(--color-bg-surface); }
</style>
