<script setup lang="ts">
import type { WorkflowRunAuditController } from '@/composables/useWorkflowRunAudit'
import { instanceKey, sameInstance, type RunInstanceKey } from '@/workflow/runIdentity'
import type { CanvasExecution } from '@/workflow/v2RunOverlay'
const props=withDefaults(defineProps<{runId:string;audit:WorkflowRunAuditController;instances:CanvasExecution[];liveVersion?:number|null;liveActive?:boolean;selectedInstance?:RunInstanceKey|null;nodeNames?:Record<string,string>|null}>(),{liveVersion:null,liveActive:false,selectedInstance:null,nodeNames:null})
const emit=defineEmits<{'select-instance':[key:RunInstanceKey]}>()
const nameOf=(key:string|null):string=>(key&&props.nodeNames?.[key])||key||'—'
</script>
<template>
<aside class="run-overlay" aria-label="画布运行实例">
 <p>实时过程 · {{ runId }} · v{{ liveVersion ?? '—' }} · {{ liveActive ? '运行中' : '接收已结束或停止' }}</p>
 <p>只读审计 · {{ runId }} · v{{ audit.tree.value.find(r=>r.run_id===runId)?.workflow_version ?? '—' }}；身份核对后才定位画布。</p>
 <button class="app-btn app-btn--secondary" data-testid="load-overlay" :disabled="audit.loading.value" @click="audit.load()">读取完成态</button><p v-if="audit.error.value" role="alert">{{ audit.error.value }}</p>
 <ul><li v-for="instance in instances" :key="JSON.stringify(instanceKey(instance))"><button class="app-btn app-btn--secondary" :data-testid="instance.id===undefined?'live-instance':'audit-instance'" :data-instance-id="instance.instance_id" :aria-pressed="sameInstance(instanceKey(instance),selectedInstance)" @click="emit('select-instance',instanceKey(instance))">{{ instanceKey(instance).kind }} · {{ nameOf(instance.node_key) }} · {{ instance.status }} · {{ instance.run_id }} / {{ instance.execution_id }}<span v-if="instance.iteration_index!==null"> · 轮次 {{ instance.iteration_index }}</span><span v-if="instance.attempt!==undefined"> · attempt {{ instance.attempt }}</span><span v-if="instance.parent_run_id"> · 子流 {{ instance.parent_run_id }} / {{ nameOf(instance.parent_node_key) }}</span><span v-if="instance.sub_run_id"> → {{ instance.sub_run_id }}</span><span v-if="instance.duration_ms!==undefined"> · {{ instance.duration_ms }} ms</span></button><span v-if="!instance.canvas_key">身份未核对，仅查看记录。</span></li></ul>
</aside>
</template>
<style scoped>
.run-overlay { overflow:auto;padding:8px;font-size:12px;overflow-wrap:anywhere; } button { text-align:left;max-width:100%;white-space:normal; } ul { padding-left:16px; }
</style>
