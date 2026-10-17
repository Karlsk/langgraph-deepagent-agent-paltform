<script setup lang="ts">
/**
 * ModelDiscoverDialog 上游模型发现弹窗（task-025）：
 * - 顶部"拉取上游模型"按钮：调 discoverProviderModels(providerName) 拉取
 *   上游 /models 列表并展示到 el-table；
 * - 勾选行 → 底部"创建 N 个"按钮按 id/name/model_id 循环调
 *   createProviderModel 创建；
 * - 部分失败降级：成功 N 失败 M 弹通知；emit 'created' 让父组件刷新；
 * - ANTHROPIC provider 应在父组件禁用入口（"从上游发现"按钮 disabled）。
 */
import { onBeforeUnmount, ref, watch } from 'vue'

import {
  createProviderModel,
  discoverProviderModels,
  type RemoteModelInfo,
} from '@/api/provider'
import { notifyError, notifyWarning } from '@/utils/notify'

const props = defineProps<{
  /** 当前 provider 名称（来自 ProviderList 行） */
  providerName: string
  modelValue: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  /** 创建完成后通知父组件刷新模型列表（哪怕部分失败） */
  created: []
}>()

const models = ref<RemoteModelInfo[]>([])
const selectedRows = ref<RemoteModelInfo[]>([])
const loading = ref(false)
const creating = ref(false)

function resetResults(): void {
  models.value = []
  selectedRows.value = []
}

let cycle = 0
let fetchGeneration = 0
let batchGeneration = 0
let disposed = false
let active = props.modelValue
function invalidate(): void {
  cycle++
  fetchGeneration++
  batchGeneration++
  resetResults()
  loading.value = false
  creating.value = false
}
watch([() => props.modelValue, () => props.providerName], () => {
  invalidate()
  active = props.modelValue
}, { flush: 'sync' })
onBeforeUnmount(() => { disposed = true; invalidate() })

async function handleFetch(): Promise<void> {
  if (!active || disposed || creating.value) return
  const request = ++fetchGeneration
  const owner = cycle
  const name = props.providerName
  const current = () => !disposed && active && owner === cycle && request === fetchGeneration
  resetResults()
  loading.value = true
  try {
    const rows = await discoverProviderModels(name, current)
    if (current()) models.value = rows
  } catch {
    if (current()) resetResults()
  } finally {
    if (current()) loading.value = false
  }
}

function handleSelectionChange(rows: RemoteModelInfo[]): void {
  if (!active || loading.value) return
  selectedRows.value = rows.filter(row => models.value.includes(row))
}

function handleClose(): void {
  active = false
  invalidate()
  emit('update:modelValue', false)
}

async function handleCreateSelected(): Promise<void> {
  const targets = [...selectedRows.value]
  if (!active || disposed || loading.value || targets.length === 0 || creating.value) {
    return
  }
  const providerName = props.providerName
  const owner = cycle
  const request = ++batchGeneration
  const current = () => !disposed && active && owner === cycle && request === batchGeneration
  creating.value = true
  let succeeded = 0
  let failed = 0
  try {
    for (const row of targets) {
      try {
        await createProviderModel(providerName, {
          name: row.id,
          model_id: row.id,
          enabled: true,
        }, current)
        succeeded += 1
      } catch {
        failed += 1
      }
    }
  } finally {
    if (current()) creating.value = false
  }

  if (!current()) return
  if (failed === 0) {
    notifyWarning(`已创建 ${succeeded} 个模型`)
  } else if (succeeded === 0) {
    notifyError(`创建失败：${failed} 个模型均未创建`)
  } else {
    notifyWarning(`部分成功：成功 ${succeeded} / 失败 ${failed}`)
  }

  emit('created')
}
</script>

<template>
  <el-dialog
    :model-value="modelValue"
    title="从上游发现模型"
    class="provider-discover-dialog"
    width="min(720px, calc(100vw - 64px))"
    append-to-body
    top="152px"
    @update:model-value="(value: boolean) => { if (!value) handleClose() }"
    @close="handleClose"
  >
    <div class="discover-dialog__toolbar">
      <el-button
        class="app-btn app-btn--secondary"
        :loading="loading"
        :disabled="creating"
        @click="handleFetch"
      >
        拉取上游模型
      </el-button>
      <span class="discover-dialog__hint">
        将拉取上游 <code>/models</code> 列表（不含密钥），勾选后批量创建到本 provider 下。
      </span>
    </div>

    <el-table
      :key="fetchGeneration"
      :data="models"
      max-height="min(44dvh, 420px)"
      v-loading="loading"
      empty-text="暂无数据（请先拉取上游模型）"
      stripe
      size="small"
      @selection-change="handleSelectionChange"
    >
      <el-table-column type="selection" width="48" />
      <el-table-column prop="id" label="模型 ID" min-width="220" />
      <el-table-column prop="owned_by" label="来源" width="140">
        <template #default="{ row }">
          {{ (row as RemoteModelInfo).owned_by ?? '—' }}
        </template>
      </el-table-column>
    </el-table>

    <template #footer>
      <el-button @click="handleClose">关闭</el-button>
      <el-button
        class="app-btn app-btn--primary"
        :disabled="selectedRows.length === 0 || creating"
        :loading="creating"
        @click="handleCreateSelected"
      >
        创建 {{ selectedRows.length }} 个
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.discover-dialog__toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 12px;
}
.discover-dialog__hint {
  font-size: 12px;
  color: var(--color-text-secondary);
}
.discover-dialog__hint code {
  font-family: var(--app-font-display);
}
/* Teleported dialog still carries this component's scope id. */
:global(.provider-discover-dialog) { max-height: calc(100dvh - 176px); display: flex; flex-direction: column; margin-bottom: 24px; }
:global(.provider-discover-dialog > .el-dialog__body) { min-height: 0; overflow: auto; }
:global(.provider-discover-dialog > .el-dialog__footer) { flex-shrink: 0; }
</style>