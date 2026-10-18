<script setup lang="ts">
/**
 * 运行轨迹面板：单次 run 的概要、节点时间线与子工作流运行树。
 *
 * 数据源（app/workflow/api.py）：
 *   - `GET /workflows/{id}/runs/{run_id}` → 详情 + `nodes[]`（spec-p3 逐节点审计）；
 *   - `GET /workflows/{id}/runs?root_run_id=` → 完整运行树（不带弃用响应头）。
 * 老 run 没有 nodes 审计行时回落到 `execution_logs`，保证历史轨迹仍可读。
 */
import { computed, ref, watch } from 'vue'

import { useWorkflowRunAudit, type WorkflowRunAuditController } from '@/composables/useWorkflowRunAudit'
import type { RunInstanceKey } from '@/workflow/runIdentity'
const props = defineProps<{ workflowId: string; runId: string | null; audit?: WorkflowRunAuditController }>()
const emit = defineEmits<{ 'select-instance': [key: RunInstanceKey] }>()
const owned = props.audit ? null : useWorkflowRunAudit(()=>props.workflowId,()=>props.runId)
const audit = props.audit ?? owned!
const { detail: data, tree, loading, error } = audit
const STATUS_LABEL: Record<string,string> = { running:'运行中', success:'成功', failed:'失败' }
const expanded = ref<Set<number>>(new Set())
watch(()=>[props.workflowId,props.runId] as const,()=>{expanded.value=new Set();if(owned)void owned.load()},{immediate:true})
function selectNode(id: number, runId: string): void {
  const key:RunInstanceKey={runId,kind:'audit',id:String(id)}
  if (owned) audit.selectInstance(key)
  emit('select-instance',key)
}
const statusLabel = computed(() => STATUS_LABEL[data.value?.status ?? ''] ?? '未知')

/** 有开始时间的节点按时间轴排序，缺时间的排在最后（稳定序）。 */
const nodes = computed(() => {
  const rows = [...(data.value?.nodes ?? [])]
  return rows.sort((left, right) => startedAt(left.started_at) - startedAt(right.started_at))
})

const treeRows = computed(() => {
  const parentOf = new Map(tree.value.map((row) => [row.run_id, row.parent_run_id]))
  return tree.value.map((row) => ({ row, depth: depthOf(row.run_id, parentOf) }))
})

function startedAt(value?: string | null): number {
  if (!value) return Number.MAX_SAFE_INTEGER
  const parsed = Date.parse(value)
  return Number.isNaN(parsed) ? Number.MAX_SAFE_INTEGER : parsed
}

function depthOf(runId: string, parentOf: Map<string, string | null>): number {
  let depth = 0
  let parent = parentOf.get(runId) ?? null
  while (parent !== null && parentOf.has(parent) && depth < 32) {
    depth += 1
    parent = parentOf.get(parent) ?? null
  }
  return depth
}

function toggle(nodeId: number | undefined, index: number): void {
  const key = nodeId ?? index
  const next = new Set(expanded.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expanded.value = next
}

function isOpen(nodeId: number | undefined, index: number): boolean {
  return expanded.value.has(nodeId ?? index)
}

function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return '—'
  if (ms < 1000) return `${Math.round(ms)}ms`
  return `${(ms / 1000).toFixed(2)}s`
}

function createdLabel(iso: string | null | undefined): string {
  if (!iso) return '—'
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString(undefined, { hour12: false })
}

function asJson(value: unknown): string {
  try {
    return JSON.stringify(value ?? null, null, 2)
  } catch {
    return String(value)
  }
}

const metaItems = computed(() => {
  const detail = data.value
  if (!detail) return []
  return [
    { label: '版本', value: detail.workflow_version == null ? '未记录' : `v${detail.workflow_version}` },
    { label: '类型', value: detail.kind === 'chat' ? '对话' : '任务' },
    { label: '模式', value: detail.mode ?? '—' },
    { label: '触发', value: detail.trigger ?? '—' },
    { label: '触发人', value: detail.created_by || '—' },
    { label: '会话', value: detail.session_id || '—' },
    { label: 'Trace', value: detail.trace_id || '—' },
  ]
})
</script>

<template>
  <section class="run-trace" data-testid="workflow-run-trace">
    <p v-if="!runId" class="run-trace__hint" data-testid="trace-empty">选择左侧一条运行记录查看轨迹。</p>
    <p v-else-if="loading && !data" class="run-trace__hint" data-testid="trace-loading">轨迹加载中…</p>
    <p v-else-if="error && !data" class="run-trace__error" data-testid="trace-error" role="alert">轨迹读取失败，请稍后重试。</p>

    <template v-else-if="data">
      <p v-if="error" role="alert">运行树未确认；已授权的本次详情仍可查看。</p>
      <header class="run-trace__head">
        <div class="run-trace__title">
          <span class="run-trace__badge" :data-status="data.status" data-testid="trace-status">{{ statusLabel }}</span>
          <code data-testid="trace-run-id">{{ data.run_id }}</code>
        </div>
        <dl class="run-trace__facts">
          <div><dt>耗时</dt><dd data-testid="trace-duration">{{ formatDuration(data.duration_ms) }}</dd></div>
          <div><dt>节点数</dt><dd>{{ data.node_count }}</dd></div>
          <div><dt>开始时间</dt><dd data-testid="trace-created">{{ createdLabel(data.created_at) }}</dd></div>
        </dl>
        <dl class="run-trace__meta" data-testid="trace-meta">
          <div v-for="item in metaItems" :key="item.label"><dt>{{ item.label }}</dt><dd>{{ item.value }}</dd></div>
        </dl>
      </header>

      <p v-if="data.error_message" class="run-trace__failure" data-testid="trace-error-message" role="alert">
        {{ data.error_message }}
      </p>

      <article class="run-trace__card">
        <h2>输入</h2>
        <pre data-testid="trace-input">{{ asJson(data.input_data) }}</pre>
        <h2>输出</h2>
        <pre data-testid="trace-output">{{ asJson(data.output_data) }}</pre>
      </article>

      <article class="run-trace__card">
        <h2>节点时间线</h2>
        <p v-if="!nodes.length && !data.execution_logs.length" class="run-trace__hint" data-testid="trace-nodes-empty">
          该运行没有节点审计记录。
        </p>

        <ol v-if="nodes.length" class="run-trace__timeline" data-testid="trace-node-list">
          <li
            v-for="(node, index) in nodes"
            :key="node.id ?? index"
            class="run-trace__node"
            :data-testid="`trace-node-${index}`"
            :data-status="node.status"
          >
            <button
              type="button"
              class="run-trace__node-head"
              :data-testid="`trace-node-toggle-${index}`"
              :aria-expanded="isOpen(node.id, index)"
              @click="toggle(node.id, index)"
            >
              <span class="run-trace__badge" :data-status="node.status">{{ STATUS_LABEL[node.status] ?? node.status }}</span>
              <strong data-testid="trace-node-key">{{ node.node_key }}</strong>
              <span class="run-trace__node-type">{{ node.node_type }}</span>
              <span v-if="(node.attempt ?? 1) > 1" class="run-trace__node-tag">第 {{ node.attempt }} 次</span>
              <span v-if="node.iteration_index !== null" class="run-trace__node-tag">循环 #{{ node.iteration_index }}</span>
              <span class="run-trace__node-duration">{{ formatDuration(node.duration_ms) }}</span>
            </button>
            <div v-if="isOpen(node.id, index)" class="run-trace__node-body" :data-testid="`trace-node-body-${index}`">
              <p v-if="node.error" class="run-trace__failure" :data-testid="`trace-node-error-${index}`">{{ node.error }}</p>
              <button type="button" class="app-btn app-btn--secondary" @click="selectNode(node.id, node.run_id)">选择此实例</button>
              <h3>输入</h3>
              <pre>{{ asJson(node.inputs) }}</pre>
              <h3>输出</h3>
              <pre>{{ asJson(node.outputs) }}</pre>
              <template v-if="node.tokens">
                <h3>Token</h3>
                <pre data-testid="trace-node-tokens">{{ asJson(node.tokens) }}</pre>
              </template>
              <p v-if="node.sub_run_id" class="run-trace__hint">子工作流 run：<code>{{ node.sub_run_id }}</code></p>
            </div>
          </li>
        </ol>

        <ol v-else-if="data.execution_logs.length" class="run-trace__timeline" data-testid="trace-log-list">
          <li v-for="(log, index) in data.execution_logs" :key="index" class="run-trace__node" :data-status="log.error ? 'failed' : 'success'">
            <span class="run-trace__badge" :data-status="log.error ? 'failed' : 'success'">{{ log.error ? '失败' : '成功' }}</span>
            <strong>{{ log.node_name }}</strong>
            <span class="run-trace__node-type">{{ log.node_type }}</span>
            <span class="run-trace__node-duration">{{ formatDuration(log.execution_time_ms) }}</span>
            <p v-if="log.error" class="run-trace__failure">{{ log.error }}</p>
          </li>
        </ol>
      </article>


    </template>
    <button v-if="error && audit.selectedRunId.value" class="app-btn app-btn--secondary" data-testid="trace-retry" @click="audit.load()">重试所选运行</button>
      <article v-if="treeRows.length > 1" class="run-trace__card">
        <h2>运行树</h2>
        <ul class="run-trace__tree" data-testid="trace-tree">
          <li
            v-for="item in treeRows"
            :key="item.row.run_id"
            class="run-trace__tree-row"
            :data-testid="`trace-tree-${item.row.run_id}`"
            :data-depth="item.depth"
            :style="{ paddingLeft: `${item.depth * 14}px` }"
          >
            <span class="run-trace__badge" :data-status="item.row.status">{{ STATUS_LABEL[item.row.status] ?? item.row.status }}</span>
            <button type="button" class="app-btn app-btn--secondary" @click="audit.selectRun(item.row.run_id)">{{ item.row.run_id }}</button>
            <span class="run-trace__node-type">{{ item.row.workflow_id }}</span>
            <span v-if="item.row.parent_node_key" class="run-trace__node-tag">via {{ item.row.parent_node_key }}</span>
          </li>
        </ul>
      </article>
  </section>
</template>

<style scoped>
.run-trace { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.run-trace__head {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 14px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-lg);
  background: var(--color-bg-surface);
}
.run-trace__title { display: flex; align-items: center; gap: 8px; }
.run-trace__title code { color: var(--color-text-primary); font-size: 13px; }
.run-trace__facts,
.run-trace__meta { display: flex; flex-wrap: wrap; gap: 6px 16px; margin: 0; }
.run-trace__facts div,
.run-trace__meta div { display: flex; gap: 6px; font-size: 12px; }
.run-trace__facts dt,
.run-trace__meta dt { color: var(--color-text-tertiary); }
.run-trace__facts dd,
.run-trace__meta dd { overflow: hidden; margin: 0; color: var(--color-text-secondary); text-overflow: ellipsis; white-space: nowrap; }
.run-trace__badge {
  padding: 1px 8px;
  border-radius: var(--radius-sm);
  background: var(--color-bg-subtle);
  color: var(--color-text-secondary);
  font-size: 12px;
}
.run-trace__badge[data-status='success'] {
  background: color-mix(in srgb, var(--color-success-600) 12%, var(--color-bg-surface));
  color: var(--color-success-600);
}
.run-trace__badge[data-status='failed'] {
  background: color-mix(in srgb, var(--color-danger-600) 12%, var(--color-bg-surface));
  color: var(--color-danger-600);
}
.run-trace__badge[data-status='running'] { background: var(--color-primary-50); color: var(--color-primary-600); }
.run-trace__card {
  padding: 12px 14px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-lg);
  background: var(--color-bg-surface);
}
.run-trace__card h2 { margin: 0 0 6px; font-size: 13px; color: var(--color-text-primary); }
.run-trace__card h3 { margin: 8px 0 4px; font-size: 12px; color: var(--color-text-secondary); }
.run-trace__card pre {
  max-height: 260px;
  margin: 0;
  padding: 8px 10px;
  overflow: auto;
  border-radius: var(--radius-md);
  background: var(--color-bg-subtle);
  color: var(--color-text-primary);
  font-family: var(--app-font-mono, monospace);
  font-size: 12px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.run-trace__timeline { display: flex; flex-direction: column; gap: 6px; margin: 0; padding: 0; list-style: none; }
.run-trace__node { border: 1px solid var(--color-border-default); border-radius: var(--radius-md); }
.run-trace__node-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 7px 10px;
  border: 0;
  background: none;
  font-size: 12px;
  text-align: left;
  cursor: pointer;
}
.run-trace__node-head strong { color: var(--color-text-primary); }
.run-trace__node-type,
.run-trace__node-tag { color: var(--color-text-tertiary); }
.run-trace__node-duration { margin-left: auto; color: var(--color-text-secondary); }
.run-trace__node-body { padding: 0 10px 10px; border-top: 1px solid var(--color-border-default); }
.run-trace__tree { display: flex; flex-direction: column; gap: 4px; margin: 0; padding: 0; list-style: none; }
.run-trace__tree-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 12px; }
.run-trace__hint { margin: 0; color: var(--color-text-tertiary); font-size: 12px; }
.run-trace__failure { margin: 6px 0 0; color: var(--color-danger-600); font-size: 12px; overflow-wrap: anywhere; }
.run-trace__error { margin: 0; color: var(--color-danger-600); font-size: 13px; }
</style>
