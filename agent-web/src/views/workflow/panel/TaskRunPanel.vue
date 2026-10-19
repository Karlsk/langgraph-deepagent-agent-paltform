<script setup lang="ts">
import { computed, ref } from 'vue'
import type { WorkflowTaskRunController } from '@/composables/useWorkflowTaskRun'
import type { WorkflowRunAuditController } from '@/composables/useWorkflowRunAudit'
import type { CanvasExecution } from '@/workflow/v2RunOverlay'
import type { WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { instanceKey, sameInstance } from '@/workflow/runIdentity'
import TaskRunView from './TaskRunView.vue'
import WorkflowRunTracePanel from './WorkflowRunTracePanel.vue'
const props=defineProps<{controller:WorkflowTaskRunController;audit:WorkflowRunAuditController;blocked:boolean;currentDefinition:WorkflowDefinitionV2DTO|null;instances?:CanvasExecution[];instanceFilter?:string|null}>()
const emit=defineEmits<{'select-instance':[key:ReturnType<typeof instanceKey>];'all-instances':[]}>()
const tab=ref<'result'|'details'|'trace'>('result')
const selected=computed(()=>[...props.controller.instances.value,...props.audit.instances.value].find(i=>sameInstance(instanceKey(i),props.audit.selectedInstance.value)) ?? null)
const detail=computed(()=>props.audit.detail.value)
const selectedRun=computed(()=>props.audit.selectedRunId.value ?? props.controller.rootRunId.value)
const selectedTaskResult=computed(()=>selectedRun.value===props.controller.rootRunId.value && props.controller.result.value?.run_id===selectedRun.value ? props.controller.result.value : null)
const actualVersion=computed(()=>{
 const version=props.controller.workflowVersion.value
 if(version!==null)return version
 const root=props.controller.rootRunId.value
 const recorded=root ? props.audit.detailsByRun.value[root] : null
 return recorded && recorded.run_id===root && recorded.workflow_id===props.controller.definition.value?.workflow_id ? recorded.workflow_version ?? null : null
})
const result=computed(()=>{
 if(selectedTaskResult.value)return {...selectedTaskResult.value,source:'任务事件'}
 const recorded=detail.value
 return recorded && recorded.run_id===selectedRun.value && recorded.status!=='running' ? {run_id:recorded.run_id,workflow_version:recorded.workflow_version,duration_ms:recorded.duration_ms,outputs:recorded.output_data,source:'授权审计'} : null
})
const fields=computed(()=>[
 {label:'输入',value:selected.value ? selected.value.inputs : detail.value?.input_data},
 {label:'输出',value:selected.value ? selected.value.outputs : detail.value?.output_data ?? selectedTaskResult.value?.outputs},
 {label:'开始时间',value:selected.value ? selected.value.started_at : detail.value?.created_at},
 {label:'结束时间',value:selected.value?.finished_at},
 {label:'耗时 ms',value:props.audit.selectedInstance.value ? selected.value?.duration_ms : detail.value?.duration_ms ?? selectedTaskResult.value?.duration_ms},
])
const json=(v:unknown):string=>v===null||v===undefined?'未记录':JSON.stringify(v,null,2)
</script>
<template>
<section class="task-run-panel" aria-label="运行输入与结果" data-testid="task-run-panel">
 <p>当前文档 v{{ currentDefinition?.version ?? '—' }}<span v-if="blocked"> · 草稿未保存或无效，仅查看已有任务；新执行请先保存。</span></p>
 <TaskRunView :controller="controller" :blocked="blocked" :actual-version="actualVersion" :show-result="false" hide-continues />
 <p v-if="actualVersion !== null && currentDefinition?.version !== actualVersion" role="status" data-testid="run-current-version-mismatch">当前文档 v{{ currentDefinition?.version ?? '—' }} 与实际运行 v{{ actualVersion }} 不同；实例须核对身份后才能定位。</p>
 <section v-if="controller.rootRunId.value" aria-label="选择运行实例"><p>实例按 run / execution 或 audit 身份区分；多轮请明确选择。</p><button v-if="instanceFilter" class="app-btn app-btn--secondary" @click="emit('all-instances')">全部实例</button><ul><li v-for="instance in instances ?? []" :key="JSON.stringify(instanceKey(instance))"><button class="app-btn app-btn--secondary" data-testid="run-select-instance" :data-instance-id="instance.instance_id" :aria-pressed="sameInstance(instanceKey(instance),audit.selectedInstance.value)" @click="emit('select-instance',instanceKey(instance))">{{ instanceKey(instance).kind }} · {{ instance.node_key }} · {{ instance.run_id }} / {{ instanceKey(instance).id }} · 轮次 {{ instance.iteration_index ?? '未记录' }} · attempt {{ instance.attempt ?? '未记录' }} · {{ instance.status }}<span v-if="instance.parent_run_id"> · 子流 {{ instance.parent_run_id }} / {{ instance.parent_node_key }}</span></button><button class="app-btn app-btn--secondary" :disabled="!instance.canvas_key" @click="emit('select-instance',instanceKey(instance))">定位画布</button><span v-if="!instance.canvas_key">身份未核对，仅查看记录。</span></li></ul><p v-if="audit.selectedInstance.value" data-testid="run-selected-identity">{{ audit.selectedInstance.value.kind }} · {{ audit.selectedInstance.value.runId }} / {{ audit.selectedInstance.value.id }}</p></section>
 <p v-if="controller.rootRunId.value && !controller.result.value && controller.deliveryStatus.value !== 'success'" data-testid="audit-delivery-status">{{ controller.deliveryStatus.value === 'failed' ? '任务事件交付失败，审计输出单独展示。' : '任务事件交付终态未确认，审计输出单独展示。' }}</p>
 <nav aria-label="运行视图"><button v-for="item in ([['result','结果'],['details','详情'],['trace','追踪']] as const)" :key="item[0]" class="app-btn app-btn--secondary" :data-testid="`run-tab-${item[0]}`" :aria-pressed="tab===item[0]" @click="tab=item[0]">{{ item[1] }}</button></nav>
 <section v-show="tab==='result'" :inert="tab!=='result'||undefined" data-testid="run-result"><h3>业务结果</h3><template v-if="result"><p>{{ result.source }} · {{ result.run_id }} · v{{ result.workflow_version ?? '未记录' }} · {{ result.duration_ms ?? '未记录' }} ms</p><pre>{{ json(result.outputs) }}</pre></template><p v-else>尚未收到所选运行的业务结果。</p></section>
 <section v-show="tab==='details'" :inert="tab!=='details'||undefined" data-testid="run-details"><h3>运行详情</h3><p v-if="selected">状态：{{ selected.status }}</p><p v-if="selected?.error" role="alert" data-testid="run-instance-error">{{ selected.error }}</p><p v-if="audit.selectedInstance.value">{{ audit.selectedInstance.value.kind }} · {{ audit.selectedInstance.value.runId }} / {{ audit.selectedInstance.value.id }}</p><p v-if="selected">{{ selected.node_key }} · 轮次 {{ selected.iteration_index ?? '未记录' }} · attempt {{ selected.attempt ?? '未记录' }}</p><dl><template v-for="field in fields" :key="field.label"><dt>{{ field.label }}</dt><dd><pre>{{ json(field.value) }}</pre></dd></template><dt>Tokens</dt><dd><pre data-testid="run-detail-tokens">{{ json(selected?.tokens) }}</pre></dd></dl></section>
 <section v-show="tab==='trace'" :inert="tab!=='trace'||undefined"><WorkflowRunTracePanel :workflow-id="currentDefinition?.workflow_id ?? ''" :run-id="controller.rootRunId.value" :audit="audit" @select-instance="emit('select-instance',$event)" /></section>
 <button v-if="controller.rootRunId.value" class="app-btn app-btn--secondary" data-testid="load-run-audit" :disabled="audit.loading.value" @click="audit.load()">读取运行审计（只读）</button><p v-if="audit.error.value" role="alert">{{ audit.error.value }}</p>
</section>
</template>
<style scoped>
.task-run-panel { min-width:0; display:flex; flex-direction:column; gap:12px; overflow-wrap:anywhere; }
.task-run-panel nav { display:flex;gap:6px;flex-wrap:wrap; }
.task-run-panel p { margin:0; } pre { white-space:pre-wrap;overflow-wrap:anywhere;max-width:100%;overflow:auto; } dd { margin:0; } dt { color:var(--color-text-secondary); }
</style>
