<script setup lang="ts">
import { computed } from 'vue'
import type { WorkflowTaskRunController } from '@/composables/useWorkflowTaskRun'
const props = withDefaults(defineProps<{ controller: WorkflowTaskRunController; blocked?: boolean; hideContinues?: boolean; showResult?: boolean; actualVersion?: number | null }>(), { blocked: false, hideContinues: false, showResult: true })
const { definition, values, result, issues, error, definitionLoading, loading, tree, treeLoading, deliveryStatus, recovery, rootRunId, workflowVersion, execute, openTree, stopDelivery, resume, reloadInputs } = props.controller
const displayVersion = computed(() => props.actualVersion === undefined ? workflowVersion.value : props.actualVersion)
</script>
<template>
<section class="task-run-view" data-testid="task-run-view">
<p v-if="definitionLoading">正在读取已保存的输入契约…</p>
    <p>运行服务器当前已保存定义（包括草稿）。按声明提供 inputs；object/list/json 使用 JSON。</p>
    <p v-if="definition" data-testid="task-input-source">输入来源：schema {{ definition.schema_version }} · {{ definition.kind }} · {{ definition.status }} · v{{ definition.version }}</p>
<p v-if="definition && displayVersion !== null && definition.version !== displayVersion" role="status" data-testid="task-version-mismatch">输入契约来自 v{{ definition.version }}，实际运行 v{{ displayVersion }}；输入已保留，请核对差异。本次执行未锁定读取版本。</p>
    <label v-for="field in definition?.inputs ?? []" :key="field.key" class="task-field">
      {{ field.key }} · {{ field.type }} · {{ field.required ? '必填' : '可选，留空使用默认值' }}
      <span>{{ field.description }}</span>
      <textarea v-model="values[field.key]" :data-testid="`task-input-${field.key}`" :disabled="loading" />
      <small v-if="field.fields">字段契约：{{ JSON.stringify(field.fields) }}</small>
    </label>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-for="issue in issues" :key="issue.field" role="alert">{{ issue.field }}: {{ issue.message }}</p>
    <button class="app-btn app-btn--primary" data-testid="run-task" :disabled="blocked || !definition || loading || definitionLoading" @click="execute">{{ loading ? '运行中…' : '运行' }}</button>
    <p v-if="rootRunId">运行 {{ rootRunId }} · v{{ displayVersion ?? '—' }}</p>
    <p v-if="recovery" role="alert">过程补读不完整；请查看有权审计，{{ result ? '业务输出已收到，交付状态须单独确认。' : '结果状态尚未确认。' }}</p>
    <section v-if="showResult && result">
      <h3>执行结果</h3>
      <p>{{ result.run_id }} · v{{ result.workflow_version }} · {{ result.duration_ms }} ms</p>
      <pre>{{ JSON.stringify(result.outputs, null, 2) }}</pre>
    </section>
    <p v-if="result && deliveryStatus !== 'success'" data-testid="delivery-status">{{ deliveryStatus === 'failed' ? '交付失败，请查看运行审计。' : '交付终态未确认，正在等待补读或审计确认。' }}</p>
    <button v-if="showResult && rootRunId && (result || recovery)" class="app-btn app-btn--secondary" data-testid="run-tree-link" :disabled="treeLoading" @click="openTree">查看运行审计树</button>
    <ul v-if="showResult && tree" data-testid="run-tree">
      <li v-for="row in tree" :key="row.run_id">{{ row.run_id }} · {{ row.workflow_id }} v{{ row.workflow_version }} · {{ row.status }}<span v-if="row.parent_run_id"> ← {{ row.parent_run_id }} / {{ row.parent_node_key }}</span></li>
    </ul>

<button v-if="loading" class="app-btn app-btn--secondary" data-testid="task-stop-delivery" @click="stopDelivery">停止接收</button>
<p>{{ hideContinues ? '隐藏视图继续接收' : '关闭弹窗结束本次接收，重开后经授权恢复' }}；停止接收不等于服务端取消。</p>
<button class="app-btn app-btn--secondary" data-testid="task-reload-inputs" :disabled="loading || definitionLoading" @click="reloadInputs">重新读取输入契约（保留输入）</button>
<button v-if="recovery" class="app-btn app-btn--secondary" data-testid="task-resume" :disabled="loading" @click="resume">恢复接收已有任务</button>
</section>
</template>
<style scoped>
.task-run-view { min-width: 0; display: flex; flex-direction: column; gap: 10px; }
.task-field { display: flex; flex-direction: column; gap: 6px; }
textarea, pre { box-sizing: border-box; width: 100%; min-width: 0; overflow: auto; font-family: monospace; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; } [role="alert"] { color: var(--color-danger-600); }
</style>
