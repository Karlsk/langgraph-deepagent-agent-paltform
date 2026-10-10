<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { listWorkflows, listWorkflowVersions, type WorkflowSummary, type WorkflowVersionSummary } from '@/api/workflow'
import type { VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import NodeValueFieldsV2 from './NodeValueFieldsV2.vue'
const props = withDefaults(defineProps<{ config: Record<string, unknown>; readonly?: boolean; excludeWorkflowId?: string; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null }>(), { readonly: false, excludeWorkflowId: '', catalog: null })
const emit = defineEmits<{ 'update:config': [value: Record<string, unknown>]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const workflows = ref<WorkflowSummary[]>([])
const versions = ref<WorkflowVersionSummary[]>([])
const failed = ref(false)
const loading = ref(false)
const page = ref(1)
const total = ref(0)
let generation = 0
const options = computed(() => workflows.value.filter(w => w.workflow_id !== (props.excludeWorkflowId || props.definition?.workflow_id) && w.kind === 'task'))
const fields = computed(() => Object.fromEntries(Object.entries(props.config).filter(([key]) => !['workflow_id', 'version'].includes(key))))
function patch(value: Record<string, unknown>): void { if (!props.readonly) { emit('draft-change'); emit('update:config', { ...props.config, ...value }) } }
function target(event: Event): void { patch({ workflow_id: (event.target as HTMLSelectElement).value, version: null }) }
async function loadVersions(reset = true): Promise<void> {
  const token = ++generation
  if (reset) { versions.value = []; page.value = 1; total.value = 0 }
  const id = props.config.workflow_id
  if (typeof id !== 'string' || !id) return
  loading.value = true
  try {
    const result = await listWorkflowVersions(id, page.value, 20)
    if (token !== generation) return
    versions.value = [...versions.value, ...result.items]
    total.value = result.total
    failed.value = false
  } catch { if (token === generation) failed.value = true }
  finally { if (token === generation) loading.value = false }
}
function more(): void { page.value++; void loadVersions(false) }
watch(() => props.config.workflow_id, () => { void loadVersions() }, { immediate: true })
onMounted(async () => { try { workflows.value = await listWorkflows() } catch { failed.value = true } })
</script>
<template>
  <div class="subworkflow-node-form">
    <fieldset :disabled="readonly">
      <label>已存在的 task 工作流 <select data-testid="subworkflow-target" :value="config.workflow_id" @change="target"><option value="">选择目标</option><option v-if="config.workflow_id && !options.some(w => w.workflow_id === config.workflow_id)" :value="String(config.workflow_id)" disabled>{{ config.workflow_id }}（当前不可选，原值保留）</option><option v-for="w in options" :key="w.workflow_id" :value="w.workflow_id">{{ w.workflow_id }}</option></select></label>
      <label>不可变版本 <select data-testid="subworkflow-version" :value="config.version ?? ''" @change="patch({ version: ($event.target as HTMLSelectElement).value ? Number(($event.target as HTMLSelectElement).value) : null })"><option value="">自动钉选</option><option v-if="config.version && !versions.some(v => v.version === config.version && v.kind === 'task')" :value="Number(config.version)" disabled>v{{ config.version }}（尚未加载或不可选，保留原 pin）</option><option v-for="v in versions.filter(v => v.kind === 'task')" :key="v.version" :value="v.version">v{{ v.version }} · {{ v.status }}</option></select></label>
      <button v-if="versions.length < total" class="app-btn app-btn--secondary" type="button" :disabled="loading" @click="more">更多版本</button>
      <button v-if="failed" class="app-btn app-btn--secondary" type="button" @click="loadVersions()">重试版本</button>
    </fieldset>
    <p v-if="failed" role="alert">目录或版本加载失败；已保存配置保留。</p>
    <p>version 为空时，预检显示自动钉选预览，保存时再次选择最新已提交快照并固化。显式 pin 不自动升级。</p>
    <p>历史版本接口仅提供摘要；输入映射按所选版本由服务端校验，outputs 保存时自动同步。task 草稿快照可用于保存，发布还须检查依赖的 published 状态。</p>
    <NodeValueFieldsV2 :model-value="fields" :keys="['inputs_mapping', 'timeout']" :defaults="{ inputs_mapping: {}, timeout: 600 }" section="config" node-type="subworkflow" :readonly="readonly" @update:model-value="emit('update:config', { workflow_id: config.workflow_id, version: config.version, ...$event })" @draft-validity="emit('draft-validity', $event)" @draft-change="emit('draft-change')" />
    <p>映射值使用 JSON 字面量、{ref:[…]} 或 ${…} 模板。不会隐式继承父输入。timeout 在节点边界检查，不能强制终止已启动的同步代码。</p>
  </div>
</template>
<style scoped>label { display: flex; flex-direction: column; } p { font-size: 12px; } fieldset { min-width: 0; border: 1px solid var(--color-border-default); }</style>
