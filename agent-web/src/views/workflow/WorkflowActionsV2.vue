<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { publishWorkflow, listWorkflowVersions, type WorkflowTaskResult, type WorkflowPublishResult, type WorkflowVersionSummary } from '@/api/workflow'
import { listPublishedAgentApps, type AgentAppRow } from '@/api/agentapps'
import { createSession } from '@/api/sessions'
import type { WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { issuesFromV2Error, type LocatedV2Issue } from '@/workflow/v2Issues'
import WorkflowExecuteDialog from './WorkflowExecuteDialog.vue'
import type { WorkflowTaskRunController } from '@/composables/useWorkflowTaskRun'
import type { CanvasExecution } from '@/workflow/v2RunOverlay'

const props = defineProps<{ definition: WorkflowDefinitionV2DTO; canEdit: boolean; blocked: boolean; taskController?: WorkflowTaskRunController; taskDock?: boolean }>()
const emit = defineEmits<{ 'request-task': []; executed: [result: WorkflowTaskResult]; live: [state: { instances: CanvasExecution[]; runId: string | null; workflowVersion: number | null; active: boolean }]; taskClosed: []; published: []; busy: [value: boolean]; issue: [value: LocatedV2Issue] }>()
const router = useRouter()
const comment = ref('')
const historyMenu = ref<HTMLDetailsElement>()
function showHistory(): void {
  const menu = historyMenu.value
  if (!menu) return
  menu.open = !menu.open
  if (menu.open && !historyLoading.value) void loadVersions(1)
}
function closePopover(event: KeyboardEvent): void {
  if (event.defaultPrevented || event.isComposing || event.key !== 'Escape' || !(event.target instanceof Element)) return
  const panel = event.target.closest('details')
  if (!(panel instanceof HTMLDetailsElement)) return
  panel.open = false; panel.querySelector<HTMLElement>('summary button, summary')?.focus(); event.preventDefault(); event.stopPropagation()
}
const publishing = ref(false)
const published = ref<WorkflowPublishResult | null>(null)
const issues = ref<LocatedV2Issue[]>([])
const versions = ref<WorkflowVersionSummary[] | null>(null)
const page = ref(1)
const total = ref(0)
const historyLoading = ref(false)
const executeVisible = ref(false)
const apps = ref<AgentAppRow[]>([])
const appsLoading = ref(false)
const appError = ref('')
const sessionLoading = ref(false)
const readyApps = computed(() => apps.value.filter(app => app.engine === 'workflow'
  && app.workflow_id === props.definition.workflow_id && app.status === 'published'
  && Number.isInteger(app.workflow_version) && (app.workflow_version ?? 0) > 0))
let generation = 0

async function refreshApps(): Promise<void> {
  const current = generation
  appsLoading.value = true
  appError.value = ''
  apps.value = []
  try {
    const rows = await listPublishedAgentApps()
    if (current === generation) apps.value = rows
  } catch { if (current === generation) appError.value = '无法读取可用 App，请重试。' }
  finally { if (current === generation) appsLoading.value = false }
}
watch([() => props.definition.workflow_id, () => props.definition.kind], () => {
  generation++
  if (publishing.value) { publishing.value = false; emit('busy', false) }
  historyLoading.value = false
  published.value = null
  versions.value = null
  issues.value = []
  apps.value = []
  if (props.definition.kind === 'chat') void refreshApps()
}, { immediate: true })

async function publish(): Promise<void> {
  if (!props.canEdit || props.blocked || publishing.value) return
  const current = generation
  const workflowId = props.definition.workflow_id
  publishing.value = true
  emit('busy', true)
  issues.value = []
  published.value = null
  try {
    const result = await publishWorkflow(workflowId, comment.value || undefined)
    if (current !== generation) return
    published.value = result
    emit('published')
    // Only App publication changes a pin. A workflow publication never rewrites apps.
    if (versions.value) await loadVersions(1)
  } catch (cause) { if (current === generation) issues.value = issuesFromV2Error(cause, props.definition) }
  finally { if (current === generation) { publishing.value = false; emit('busy', false) } }
}
async function loadVersions(next: number): Promise<void> {
  if (historyLoading.value) return
  const current = generation
  historyLoading.value = true
  issues.value = []
  try {
    const response = await listWorkflowVersions(props.definition.workflow_id, next, 20)
    if (current !== generation) return
    versions.value = response.items
    page.value = response.page
    total.value = response.total
  } catch (cause) { if (current === generation) issues.value = issuesFromV2Error(cause, props.definition) }
  finally { if (current === generation) historyLoading.value = false }
}
async function openChat(app: AgentAppRow): Promise<void> {
  if (sessionLoading.value || !readyApps.value.some(row => row.id === app.id)) return
  sessionLoading.value = true
  appError.value = ''
  try {
    const session = await createSession({ agent_app_id: app.id, name: app.name })
    await router.push({ name: 'chatSession', params: { sessionId: session.session_id } })
  } catch { appError.value = '会话创建失败，请刷新 App 后重试。' }
  finally { sessionLoading.value = false }
}
/** 右键菜单等外部入口复用「Task 试运行」；守卫与按钮一致。 */
const taskEntryBlocked = computed(() => (props.blocked && !props.taskController?.rootRunId.value) || publishing.value)
function openExecute(): void {
  if (props.definition.kind !== 'task' || taskEntryBlocked.value) return
  if (props.taskDock) emit('request-task')
  else executeVisible.value = true
}
onBeforeUnmount(() => { generation++; if (publishing.value) { publishing.value = false; emit('busy', false) } })
defineExpose({ openExecute })
</script>

<template>
  <section class="workflow-actions" aria-label="工作流发布与运行" @keydown="closePopover">
    <div class="workflow-actions__buttons">
      <template v-if="canEdit">
        <details class="workflow-actions__popover" data-testid="publish-options"><summary>发布选项</summary><div class="workflow-actions__panel"><label>发布备注（可选）<input v-model="comment" data-testid="publish-comment" maxlength="512" placeholder="发布备注（可选）" :disabled="publishing" /></label></div></details>
        <button class="app-btn app-btn--primary" data-testid="publish-workflow" :disabled="blocked || publishing" @click="publish">{{ publishing ? '发布中…' : '发布已保存版本' }}</button>
      </template>
      <details ref="historyMenu" class="workflow-actions__popover"><summary @click.prevent="showHistory"><button class="app-btn app-btn--secondary" data-testid="version-history" @click.stop.prevent="showHistory">版本历史</button></summary><div class="workflow-actions__panel"><p v-if="historyLoading">正在读取版本…</p>
        <section v-if="versions !== null" aria-label="只读版本历史">
          <p>历史快照只读；编辑器始终编辑当前定义。</p>
          <ul><li v-for="version in versions" :key="version.version">v{{ version.version }} · {{ version.kind }} · {{ version.status }} · {{ version.created_at }} · {{ version.comment ?? '—' }}</li></ul>
          <button class="app-btn app-btn--secondary" data-testid="versions-prev" :disabled="page <= 1 || historyLoading" @click="loadVersions(page - 1)">上一页</button><span>第 {{ page }} 页 · {{ total }} 个版本</span><button class="app-btn app-btn--secondary" data-testid="versions-next" :disabled="page * 20 >= total || historyLoading" @click="loadVersions(page + 1)">下一页</button>
        </section>
      </div></details>
      <button v-if="definition.kind === 'task'" class="app-btn app-btn--secondary" data-testid="open-task" :disabled="taskEntryBlocked" @click="openExecute">Task 试运行</button>
    </div>
    <details v-if="blocked || published || issues.length" class="workflow-actions__popover workflow-actions__feedback" :open="issues.length > 0 || !!published"><summary>{{ issues.length ? `${issues.length} 个问题` : published ? `已发布 v${published.version}` : '请先保存' }}</summary><div class="workflow-actions__panel">
      <p v-if="blocked">请先保存有效的编辑内容，再发布或试运行。</p>
      <p v-if="published" role="status">{{ published.no_change ? '无变更，仍为' : '已发布' }} v{{ published.version }} · {{ published.published_at }}</p>
      <button v-for="(item, index) in issues" :key="index" class="workflow-actions__issue" @click="emit('issue', item)">{{ item.field }}: {{ item.message }}</button>
    </div></details>
    <details v-if="definition.kind === 'chat'" class="workflow-actions__popover"><summary>打开 Chat<span v-if="appError"> · 读取失败</span></summary><section class="workflow-actions__panel" aria-label="已发布 chat App">
      <p>Chat 通过已发布 AgentApp 会话运行；只有重新发布 App 才更新所钉版本。</p>
      <button class="app-btn app-btn--secondary" :disabled="appsLoading || sessionLoading" @click="refreshApps">刷新可用 App</button>
      <p v-if="appError" role="alert">{{ appError }}</p>
      <p v-else-if="!appsLoading && !readyApps.length">没有可用的已发布且已钉选版本的 AgentApp，请先发布 App。</p>
      <button v-for="app in readyApps" :key="app.id" :data-testid="`chat-app-${app.id}`" class="app-btn app-btn--secondary" :disabled="sessionLoading" @click="openChat(app)">{{ app.name }} · pin v{{ app.workflow_version }} · 新建会话</button>
    </section></details>
    <WorkflowExecuteDialog v-if="executeVisible" v-model="executeVisible" :workflow-id="definition.workflow_id" :controller="taskController" :blocked="blocked" @executed="emit('executed', $event)" @live="emit('live', $event)" @closed="emit('taskClosed')" />
  </section>
</template>
<style scoped>
.workflow-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; font-size: 12px; min-width: 0; }
.workflow-actions__buttons { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.workflow-actions__issue { display: block; border: 0; background: none; color: var(--color-danger-600); cursor: pointer; }

.workflow-actions__popover { position: relative; }
.workflow-actions__popover > summary { cursor: pointer; white-space: nowrap; list-style: none; padding: 5px 8px; border: 1px solid var(--color-border-default); border-radius: var(--radius-md); }
.workflow-actions__popover > summary:has(button) { padding: 0; border: 0; }
.workflow-actions__panel { box-sizing: border-box; position: absolute; right: 0; top: calc(100% + 6px); z-index: 45; width: min(420px, calc(100vw - 32px)); max-height: 55dvh; overflow: auto; padding: 12px; background: var(--color-bg-raised); border: 1px solid var(--color-border-default); border-radius: var(--radius-md); box-shadow: var(--shadow-md); overflow-wrap: anywhere; }
.workflow-actions__panel label { display: grid; gap: 6px; }
.workflow-actions__panel p { margin: 0 0 8px; }
.workflow-actions__panel ul { margin: 4px 0 8px; padding-left: 18px; }
.workflow-actions__feedback { color: var(--color-text-secondary); }
@media (max-width: 1100px) {
  .workflow-actions__popover { position: static; }
  .workflow-actions__panel { left: 12px; right: 12px; top: 100%; width: auto; }
}
</style>
