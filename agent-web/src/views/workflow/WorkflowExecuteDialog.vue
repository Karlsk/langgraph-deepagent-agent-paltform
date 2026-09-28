<script setup lang="ts">
import { ref, watch } from 'vue'
import { getWorkflow, runTask, getWorkflowRunTree, type WorkflowTaskResult, type WorkflowRunTreeRow } from '@/api/workflow'
import type { WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { issuesFromV2Error, type LocatedV2Issue } from '@/workflow/v2Issues'

const props = defineProps<{ modelValue: boolean; workflowId: string }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean]; executed: [result: WorkflowTaskResult] }>()
const definition = ref<WorkflowDefinitionV2DTO | null>(null)
const values = ref<Record<string, string>>({})
const result = ref<WorkflowTaskResult | null>(null)
const issues = ref<LocatedV2Issue[]>([])
const error = ref('')
const loading = ref(false)
const tree = ref<WorkflowRunTreeRow[] | null>(null)
const treeLoading = ref(false)
let generation = 0

watch(() => [props.modelValue, props.workflowId] as const, async ([visible]) => {
  const current = ++generation
  definition.value = null
  result.value = null
  tree.value = null
  issues.value = []
  values.value = {}
  error.value = ''
  loading.value = false
  if (!visible) return
  try {
    const loaded = await getWorkflow(props.workflowId)
    if (current !== generation) return
    if (!('schema_version' in loaded) || loaded.schema_version !== '2' || loaded.kind !== 'task') {
      error.value = '仅 DSL v2 task 可在此试运行；chat 请使用已发布 AgentApp 会话。'
      return
    }
    definition.value = loaded
    for (const field of loaded.inputs) {
      values.value[field.key] = !field.required && field.default != null
        ? field.type === 'str' ? String(field.default) : JSON.stringify(field.default)
        : ''
    }
  } catch { if (current === generation) error.value = '无法加载当前定义，请关闭后重试。' }
}, { immediate: true })

async function execute(): Promise<void> {
  if (!definition.value || loading.value) return
  const inputs: Record<string, unknown> = {}
  issues.value = []
  error.value = ''
  result.value = null
  tree.value = null
  for (const field of definition.value.inputs) {
    const raw = values.value[field.key] ?? ''
    if (raw === '' && !field.required) continue
    try { inputs[field.key] = field.type === 'str' ? raw : JSON.parse(raw) }
    catch { error.value = `${field.key}: 请输入有效 JSON 值`; return }
  }
  const current = generation
  const id = props.workflowId
  loading.value = true
  try {
    const response = await runTask(id, inputs)
    if (current !== generation) return
    result.value = response
    emit('executed', response)
  } catch (cause) {
    if (current === generation) issues.value = issuesFromV2Error(cause, definition.value)
  } finally { if (current === generation) loading.value = false }
}
async function openTree(): Promise<void> {
  if (!result.value || treeLoading.value) return
  const current = generation
  const runId = result.value.run_id
  treeLoading.value = true
  try {
    const rows = await getWorkflowRunTree(props.workflowId, runId)
    if (current === generation && result.value?.run_id === runId) tree.value = rows
  } catch { if (current === generation && result.value?.run_id === runId) error.value = '无法读取运行树，请重试。' }
  finally { treeLoading.value = false }
}
</script>

<template>
  <el-dialog :model-value="modelValue" title="Task 试运行" width="720px" @update:model-value="emit('update:modelValue', $event)">
    <p>运行服务器当前已保存定义（包括草稿）。按声明提供 inputs；object/list/json 使用 JSON。</p>
    <p v-if="definition">{{ definition.status }} · v{{ definition.version }}</p>
    <label v-for="field in definition?.inputs ?? []" :key="field.key" class="task-field">
      {{ field.key }} · {{ field.type }} · {{ field.required ? '必填' : '可选，留空使用默认值' }}
      <span>{{ field.description }}</span>
      <textarea v-model="values[field.key]" :data-testid="`task-input-${field.key}`" :disabled="loading" />
      <small v-if="field.fields">字段契约：{{ JSON.stringify(field.fields) }}</small>
    </label>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-for="issue in issues" :key="issue.field" role="alert">{{ issue.field }}: {{ issue.message }}</p>
    <button class="app-btn app-btn--primary" data-testid="run-task" :disabled="!definition || loading" @click="execute">{{ loading ? '运行中…' : '运行' }}</button>
    <section v-if="result">
      <h3>执行结果</h3>
      <p>{{ result.run_id }} · v{{ result.workflow_version }} · {{ result.duration_ms }} ms</p>
      <pre>{{ JSON.stringify(result.outputs, null, 2) }}</pre>
      <button class="app-btn app-btn--secondary" data-testid="run-tree-link" :disabled="treeLoading" @click="openTree">查看运行审计树</button>
      <ul v-if="tree" data-testid="run-tree">
        <li v-for="row in tree" :key="row.run_id">{{ row.run_id }} · {{ row.workflow_id }} v{{ row.workflow_version }} · {{ row.status }}<span v-if="row.parent_run_id"> ← {{ row.parent_run_id }} / {{ row.parent_node_key }}</span></li>
      </ul>
    </section>
  </el-dialog>
</template>
<style scoped>
.task-field { display: flex; flex-direction: column; gap: 6px; margin-bottom: 12px; }
textarea, pre { font-family: monospace; overflow: auto; }
[role="alert"] { color: var(--color-danger-600); }
</style>
