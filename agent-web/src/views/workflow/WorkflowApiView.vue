<script setup lang="ts">
/**
 * 「访问 API」页：展示该工作流的对外调用方式与 curl 示例。
 *
 * 事实口径（app/workflow/api.py）：
 *   - task 型：POST /workflows/{id}/tasks 直接跑**当前已保存**定义，发布不是调用前提；
 *   - chat 型：task 端点返回 409，必须经已发布 AgentApp 会话运行；
 *   - 发布（POST /workflows/{id}/publish）只固定版本快照，供 App pin 使用。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { getWorkflow } from '@/api/workflow'
import { useWorkflowIdentitySource } from '@/composables/useWorkflowAppIdentity'
import { buildWorkflowApiExamples, type WorkflowApiExample } from '@/workflow/apiExamples'
import type { WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

const route = useRoute()
const workflowId = computed(() => String(route.params.workflowId ?? ''))
const definition = ref<WorkflowDefinitionV2DTO | null>(null)
const loading = ref(false)
const error = ref<unknown>(null)
const copyFeedback = ref('')
const copying = ref<string | null>(null)
let copyGeneration = 0
let abort: AbortController | null = null
let generation = 0
let loadedId: string | null = null
async function loadDefinition(id: string): Promise<void> {
  const current = ++generation
  abort?.abort(); abort = new AbortController()
  copyGeneration++; copyFeedback.value = ''; copying.value = null
  if (loadedId !== id) definition.value = null
  loadedId = id
  loading.value = true
  error.value = null
  try {
    const value = await getWorkflow(id, 'json', abort.signal)
    if (current !== generation) return
    if ('yaml_text' in value || value.workflow_id !== id) throw new Error('unexpected workflow definition')
    definition.value = value
  } catch (failure) { if (current === generation) error.value = failure }
  finally { if (current === generation) loading.value = false }
}
watch(workflowId, id => { void loadDefinition(id) }, { immediate: true })
onBeforeUnmount(() => { generation++; copyGeneration++; abort?.abort() })
useWorkflowIdentitySource(computed(() => { const d = definition.value; return d ? { workflowId: d.workflow_id, name: d.name, kind: d.kind, status: d.status, version: d.version } : null }))
const isChat = computed(() => (definition.value?.kind ?? 'chat') === 'chat')
const statusText = computed(() => {
  const current = definition.value
  if (!current) return '未知'
  return `${current.status === 'published' ? '已发布' : '草稿'} · v${current.version}`
})

const examples = computed(() => definition.value && !loading.value && !error.value ? buildWorkflowApiExamples(definition.value) : [])
async function copyExample(example: WorkflowApiExample): Promise<void> {
  if (!examples.value.includes(example)) return
  const current = ++copyGeneration
  copying.value = example.key; copyFeedback.value = ''
  try {
    await navigator.clipboard.writeText(example.code)
    if (current === copyGeneration) copyFeedback.value = '已复制当前占位示例。'
  } catch { if (current === copyGeneration) copyFeedback.value = '复制失败，请手动选择下方代码。' }
  finally { if (current === copyGeneration) copying.value = null }
}
</script>

<template>
    <section class="workflow-api page-view" data-testid="workflow-api-view">
      <header class="workflow-api__head page-view__header">
        <div>
          <h1 class="workflow-api__title page-view__title">访问 API</h1>
          <p class="workflow-api__desc">
            {{ workflowId }} · {{ statusText }}
            <span v-if="definition"> · 入口 {{ definition.entry_point || '未设置' }}</span>
          </p>
        </div>
        <button type="button" class="workflow-api__reload app-btn app-btn--secondary" data-testid="api-reload" :disabled="loading" @click="loadDefinition(workflowId)">
          {{ loading ? '加载中…' : '重新读取' }}
        </button>
      </header>

      <p v-if="error" class="workflow-api__error" data-testid="api-error" role="alert">
        定义读取失败，无法生成调用示例。
      </p>

      <p v-if="loading" role="status">正在读取输入契约…</p>
      <template v-if="definition && !loading && !error">
        <article class="workflow-api__card">
          <h2>输入契约</h2>
          <p v-if="!definition.inputs.length">该工作流未声明输入，POST 空对象 <code>{}</code> 即可。</p>
          <ul v-else class="workflow-api__fields" data-testid="api-inputs">
            <li v-for="field in definition.inputs" :key="field.key">
              <code>{{ field.key }}</code> · {{ field.type }} · {{ field.required ? '必填' : '可选' }}
              <span v-if="field.description"> · {{ field.description }}</span>
            </li>
          </ul>
        </article>

        <article v-if="isChat" class="workflow-api__card" data-testid="api-chat-note">
          <h2>对话型工作流</h2>
          <p>
            chat 型不接受 task 端点调用（返回 409）。请先发布本工作流，再在「AgentApp 管理」中创建/发布
            engine=workflow 且 pin 了版本的 App，通过会话接口运行。
          </p>
        </article>
        <p>先在终端设置 BASE_URL（服务 origin，不含 /api/v1）和 TOKEN（已有访问令牌）。下列代码只含占位变量，不会读取当前登录凭据。</p>
        <p v-if="copyFeedback" data-testid="api-copy-status" role="status">{{ copyFeedback }}</p>
        <article v-for="example in examples" :key="example.key" class="workflow-api__card">
          <header class="workflow-api__code-head"><h2>{{ example.title }}</h2><button type="button" class="app-btn app-btn--secondary" :data-testid="'api-copy-' + example.key" :disabled="copying !== null" @click="copyExample(example)">{{ copying === example.key ? '复制中…' : '复制示例' }}</button></header>
          <p v-if="example.key === 'task'">返回 <code>{outputs, run_id, workflow_version, duration_ms}</code>；长任务超时上限 600 秒。</p>
          <p v-else-if="example.key === 'stream'">逐帧推送节点事件；断线后用 <code>GET /tasks/updates?task_id=&amp;cursor=</code> 补读，不是重新执行。</p>
          <p v-else>task 调用始终跑当前已保存定义；发布只固定快照，供 App pin 与版本审计使用。</p>
          <pre :data-testid="'api-curl-' + example.key">{{ example.code }}</pre>
        </article>
      </template>
    </section>
</template>

<style scoped>
.workflow-api { display: flex; flex-direction: column; gap: 14px; max-width: 900px; }
.workflow-api__head { display: flex; align-items: flex-start; gap: 12px; justify-content: space-between; }
.workflow-api__title { margin: 0; font-size: 18px; color: var(--color-text-primary); }
.workflow-api__desc { margin: 4px 0 0; color: var(--color-text-secondary); font-size: 12px; }
.workflow-api__reload {
  padding: 5px 12px;
  border: 1px solid var(--color-border-control);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
}
.workflow-api__card {
  padding: 14px 16px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-lg);
  background: var(--color-bg-surface);
  box-shadow: var(--shadow-sm);
}
.workflow-api__card h2 { margin: 0 0 6px; font-size: 14px; color: var(--color-text-primary); }
.workflow-api__card p { margin: 4px 0; color: var(--color-text-secondary); font-size: 12px; line-height: 1.6; }
.workflow-api__fields { margin: 6px 0 0; padding-left: 18px; color: var(--color-text-secondary); font-size: 12px; }
.workflow-api__card pre {
  margin: 8px 0 0;
  padding: 10px;
  overflow-x: auto;
  border-radius: var(--radius-md);
  background: var(--color-bg-subtle);
  color: var(--color-text-primary);
  font-family: var(--app-font-mono, monospace);
  font-size: 12px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.workflow-api__code-head { display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap; }
.workflow-api__error { margin: 0; color: var(--color-danger-600); font-size: 13px; }
</style>
