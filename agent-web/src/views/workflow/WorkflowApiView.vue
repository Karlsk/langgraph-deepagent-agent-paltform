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
import type { FieldDefDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

const route = useRoute()
const workflowId = computed(() => String(route.params.workflowId ?? ''))
const definition = ref<WorkflowDefinitionV2DTO | null>(null)
const loading = ref(false)
const error = ref<unknown>(null)
let generation = 0
let loadedId: string | null = null
async function loadDefinition(id: string): Promise<void> {
  const current = ++generation
  if (loadedId !== id) definition.value = null
  loadedId = id
  loading.value = true
  error.value = null
  try {
    const value = await getWorkflow(id, 'json')
    if (current !== generation) return
    if ('yaml_text' in value || value.workflow_id !== id) throw new Error('unexpected workflow definition')
    definition.value = value
  } catch (failure) { if (current === generation) error.value = failure }
  finally { if (current === generation) loading.value = false }
}
watch(workflowId, id => { void loadDefinition(id) }, { immediate: true })
onBeforeUnmount(() => { generation++ })
useWorkflowIdentitySource(computed(() => { const d = definition.value; return d ? { workflowId: d.workflow_id, name: d.name, kind: d.kind, status: d.status, version: d.version } : null }))
const isChat = computed(() => (definition.value?.kind ?? 'chat') === 'chat')
const statusText = computed(() => {
  const current = definition.value
  if (!current) return '未知'
  return `${current.status === 'published' ? '已发布' : '草稿'} · v${current.version}`
})

const PLACEHOLDER: Record<FieldDefDTO['type'], unknown> = {
  str: '示例文本',
  int: 1,
  float: 0.5,
  bool: true,
  json: {},
  list: [],
  object: {},
}

const sampleInputs = computed(() =>
  Object.fromEntries((definition.value?.inputs ?? []).map((field) => [field.key, PLACEHOLDER[field.type] ?? null])),
)
const base = '/api/v1/workflows'
const taskCurl = computed(() =>
  `curl -X POST '${base}/${workflowId.value}/tasks' \\\n  -H "Authorization: Bearer $TOKEN" \\\n  -H 'Content-Type: application/json' \\\n  -d '${JSON.stringify(sampleInputs.value)}'`,
)
const streamCurl = computed(() =>
  `curl -N -X POST '${base}/${workflowId.value}/tasks/stream' \\\n  -H "Authorization: Bearer $TOKEN" \\\n  -H 'Content-Type: application/json' \\\n  -d '${JSON.stringify(sampleInputs.value)}'`,
)
const publishCurl = computed(() =>
  `curl -X POST '${base}/${workflowId.value}/publish' \\\n  -H "Authorization: Bearer $TOKEN" \\\n  -H 'Content-Type: application/json' \\\n  -d '{"comment": "release"}'`,
)
</script>

<template>
    <section class="workflow-api" data-testid="workflow-api-view">
      <header class="workflow-api__head">
        <div>
          <h1 class="workflow-api__title">访问 API</h1>
          <p class="workflow-api__desc">
            {{ workflowId }} · {{ statusText }}
            <span v-if="definition"> · 入口 {{ definition.entry_point || '未设置' }}</span>
          </p>
        </div>
        <button type="button" class="workflow-api__reload" data-testid="api-reload" :disabled="loading" @click="loadDefinition(workflowId)">
          {{ loading ? '加载中…' : '重新读取' }}
        </button>
      </header>

      <p v-if="error" class="workflow-api__error" data-testid="api-error" role="alert">
        定义读取失败，无法生成调用示例。
      </p>

      <template v-if="definition">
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
          <p>发布（固定版本快照供 App pin）：</p>
          <pre data-testid="api-curl-publish">{{ publishCurl }}</pre>
        </article>

        <template v-else>
          <article class="workflow-api__card">
            <h2>同步执行</h2>
            <p>返回 <code>{outputs, run_id, workflow_version, duration_ms}</code>；长任务超时上限 600 秒。</p>
            <pre data-testid="api-curl-task">{{ taskCurl }}</pre>
          </article>
          <article class="workflow-api__card">
            <h2>流式执行（SSE）</h2>
            <p>逐帧推送节点事件；断线后用 <code>GET /tasks/updates?task_id=&amp;cursor=</code> 补读。</p>
            <pre data-testid="api-curl-stream">{{ streamCurl }}</pre>
          </article>
          <article class="workflow-api__card">
            <h2>发布版本</h2>
            <p>调用始终跑当前已保存定义；发布只固定快照，供 App pin 与版本审计使用。</p>
            <pre data-testid="api-curl-publish">{{ publishCurl }}</pre>
          </article>
        </template>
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
  border: 1px solid var(--color-border-default);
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
.workflow-api__error { margin: 0; color: var(--color-danger-600); font-size: 13px; }
</style>
