<script setup lang="ts">
/**
 * Provider 模型清单弹窗：管理单个 provider 下的 model config。
 *
 * 数据源：`/providers/{name}/models`（listProviderModels / createProviderModel /
 * updateProviderModel / deleteProviderModel），由 `@/api/provider` 提供。
 *
 * UI 结构：外层 el-dialog + 顶部工具栏（新增模型按钮）+ 模型表格 + 内嵌
 * WebAgentFormDialog（form 字段：name / model_id / context_size / enabled）。
 *
 * 删除走 useConfirm（与 ProviderList 一致的二次确认语义）；错误由统一请求层
 * 拦截器提示；删除 / 创建 / 编辑 成功后刷新本地 models 数组。
 */
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import type { FormRules } from 'element-plus'

import WebAgentFormDialog from '@/components/WebAgentFormDialog.vue'
import { useFormSubmission } from '@/composables/useFormSubmission'
import ModelDiscoverDialog from '@/views/provider/ModelDiscoverDialog.vue'
import {
  createProviderModel,
  deleteProviderModel,
  listProviderModels,
  updateProviderModel,
  type ModelConfigRow,
  type ModelConfigCreatePayload,
  type ProviderType,
} from '@/api/provider'
import { useConfirm } from '@/composables/useConfirm'
import { notifySuccess } from '@/utils/notify'

const props = defineProps<{
  /** 当前 provider 唯一名称（来自 ProviderList 行） */
  providerName: string
  /**
   * Provider 类型：用于"从上游发现"按钮在 ANTHROPIC 时禁用（ANTHROPIC 不支持
   * 上游 /models 端点）。ProviderList 行已携带该字段，从父组件透传即可。
   */
  providerType?: ProviderType
  modelValue: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

const models = ref<ModelConfigRow[]>([])
const loading = ref(false)
const listError = ref(false)
let hostCycle = 0
let disposed = false
const dialogRef = ref<InstanceType<typeof WebAgentFormDialog>>()
const innerDialogVisible = ref(false)
const formSubmission = useFormSubmission(dialogRef, innerDialogVisible, () => [props.modelValue, props.providerName])
watch(() => [props.modelValue, props.providerName], () => { hostCycle++; innerDialogVisible.value = false; discoverVisible.value = false }, { flush: 'sync' })
const editingName = ref<string | null>(null)
const discoverVisible = ref(false)
/** ANTHROPIC provider 不支持上游 /models 端点：禁用以避免 422。 */
const discoverDisabled = computed(() => props.providerType === 'ANTHROPIC')

interface ModelFormShape {
  name: string
  model_id: string
  context_size: number | null
  enabled: boolean
}

const formState = reactive<ModelFormShape>({
  name: '',
  model_id: '',
  context_size: null,
  enabled: true,
})

const rules: FormRules = {
  name: [{ required: true, message: '请输入模型名称', trigger: 'blur' }],
  model_id: [{ required: true, message: '请输入模型 ID', trigger: 'blur' }],
}

let listGeneration = 0
onBeforeUnmount(() => { disposed = true; hostCycle++; listGeneration++ })

async function refresh(): Promise<void> {
  if (!props.modelValue || disposed) return
  const request = ++listGeneration
  loading.value = true
  listError.value = false
  try {
    const rows = await listProviderModels(props.providerName, () => !disposed && props.modelValue && request === listGeneration)
    if (request === listGeneration) models.value = rows
  } catch {
    if (request === listGeneration) listError.value = true
  } finally {
    if (request === listGeneration) loading.value = false
  }
}

/** 关闭或切换宿主时，使旧列表请求失效；新宿主只显示自己的模型。 */
watch(
  () => [props.modelValue, props.providerName] as const,
  ([open]) => {
    listGeneration++
    models.value = []
    loading.value = false
    listError.value = false
    if (open) {
      void refresh()
    }
  },
  { immediate: true, flush: 'sync' },
)

function handleClose(): void {
  hostCycle++; listGeneration++; innerDialogVisible.value = false; discoverVisible.value = false
  emit('update:modelValue', false)
}

function handleCreate(): void {
  editingName.value = null
  formState.name = ''
  formState.model_id = ''
  formState.context_size = null
  formState.enabled = true
  // 用 WebAgentFormDialog.open() 透传空对象作为 reset；再让模板对 create 模式显示字段
  formSubmission.open()
}

function handleEdit(row: ModelConfigRow): void {
  editingName.value = row.name
  formState.name = row.name
  formState.model_id = row.model_id
  formState.context_size = row.context_size
  formState.enabled = row.enabled
  // 透传整行作为 initial data：WebAgentFormDialog 走 edit 模式（name disabled）
  formSubmission.open({
    name: row.name,
    model_id: row.model_id,
    context_size: row.context_size,
    enabled: row.enabled,
  } as unknown as Record<string, unknown>)
}

async function handleSubmit(data: Record<string, unknown>): Promise<void> {
  const raw = data as unknown as Partial<ModelFormShape>
  const name = (raw.name ?? '').trim()
  const modelId = (raw.model_id ?? '').trim()
  const contextSize =
    typeof raw.context_size === 'number'
      ? raw.context_size
      : raw.context_size === null || raw.context_size === ''
        ? null
        : Number(raw.context_size)
  const enabled = raw.enabled !== false

  if (!name || !modelId) {
    return
  }

  const submission = formSubmission.begin()
  try {
    if (editingName.value !== null) {
      const payload: Partial<ModelConfigCreatePayload> = {
        model_id: modelId,
        context_size: Number.isNaN(contextSize) ? null : contextSize,
        enabled,
      }
      await updateProviderModel(props.providerName, editingName.value, payload, submission.isCurrent)
    } else {
      const payload: ModelConfigCreatePayload = {
        name,
        model_id: modelId,
        context_size: Number.isNaN(contextSize) ? null : contextSize,
        enabled,
      }
      await createProviderModel(props.providerName, payload, submission.isCurrent)
    }
  } catch {
    return // Current errors are presented by the request interceptor.
  } finally {
    submission.finish()
  }

  if (!submission.isCurrent()) return
  dialogRef.value?.close()
  notifySuccess(`已保存：${name}`)
  await refresh()
}

function handleDelete(row: ModelConfigRow): void {
  const providerName = props.providerName
  const owner = hostCycle
  const current = () => !disposed && props.modelValue && owner === hostCycle
  const confirmAndDelete = useConfirm(
    `确定删除模型「${row.name}」吗？`,
    async () => {
      if (!current()) throw new Error('stale model confirmation')
      await deleteProviderModel(providerName, row.name, current)
      if (!current()) throw new Error('stale model deletion result')
    },
    { title: '删除确认', successMessage: '删除成功' },
  )
  void confirmAndDelete().then(async (done) => {
    if (done && current()) await refresh()
  })
}

/** 表格内嵌表格工具列：编辑 / 删除 */
</script>

<template>
  <el-dialog
    :model-value="modelValue"
    :title="`${providerName} · 模型管理`"
    class="provider-model-dialog"
    width="min(960px, calc(100vw - 32px))"
    top="24px"
    @update:model-value="(value: boolean) => { if (!value) handleClose() }"
    @close="handleClose"
  >
    <div class="model-dialog__toolbar">
      <el-button class="app-btn app-btn--primary" :disabled="loading" @click="handleCreate">
        新增模型
      </el-button>
      <el-button
        class="app-btn app-btn--secondary"
        :disabled="loading || discoverDisabled"
        @click="discoverVisible = true"
      >
        从上游发现
      </el-button>
      <span v-if="loading" class="model-dialog__loading">加载中…</span>
    </div>

    <div v-if="listError" role="alert" class="model-dialog__error">模型列表加载失败，请重试。<el-button @click="refresh">重试</el-button></div>
    <el-table
      :data="models"
      v-loading="loading"
      :empty-text="listError ? '加载失败' : '暂无模型'"
      max-height="min(58dvh, 560px)"
      stripe
      size="small"
    >
      <el-table-column prop="name" label="名称" min-width="120" />
      <el-table-column prop="model_id" label="模型 ID" min-width="200" />
      <el-table-column prop="ref" label="模型引用" min-width="200" />
      <el-table-column prop="context_size" label="上下文" width="100">
        <template #default="{ row }">
          {{ (row as ModelConfigRow).context_size ?? '—' }}
        </template>
      </el-table-column>
      <el-table-column prop="enabled" label="状态" width="80">
        <template #default="{ row }">
          <el-tag
            :type="(row as ModelConfigRow).enabled ? 'success' : 'info'"
            size="small"
          >
            {{ (row as ModelConfigRow).enabled ? '启用' : '禁用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="160">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="handleEdit(row as ModelConfigRow)">
            编辑
          </el-button>
          <el-button
            link
            type="danger"
            size="small"
            @click="handleDelete(row as ModelConfigRow)"
          >
            删除
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <WebAgentFormDialog
      ref="dialogRef"
      v-model="innerDialogVisible"
      title="模型信息"
      class="provider-model-editor"
      width="min(560px, calc(100vw - 64px))"
      :rules="rules"
      @submit="handleSubmit"
    >
      <template #default="{ form, mode }">
        <el-form-item label="名称" prop="name">
          <el-input
            v-model="form.name"
            placeholder="请输入模型名称"
            :disabled="mode === 'edit'"
          />
        </el-form-item>
        <el-form-item label="模型 ID" prop="model_id">
          <el-input v-model="form.model_id" placeholder="请输入模型 ID" />
        </el-form-item>
        <el-form-item label="上下文大小" prop="context_size">
          <el-input-number
            v-model="form.context_size"
            :min="0"
            placeholder="留空表示不限制"
            controls-position="right"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="启用" prop="enabled">
          <el-switch v-model="form.enabled" />
        </el-form-item>
      </template>
    </WebAgentFormDialog>

    <ModelDiscoverDialog
      v-model="discoverVisible"
      :provider-name="providerName"
      @created="refresh"
    />
  </el-dialog>
</template>

<style scoped>
.model-dialog__toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 12px;
}
.model-dialog__loading {
  font-size: 12px;
  color: var(--color-text-secondary);
}
.model-dialog__error { color: var(--color-danger-600); margin-bottom: 12px; }
:global(.provider-model-dialog) { max-height: calc(100dvh - 48px); display: flex; flex-direction: column; margin-bottom: 24px; }
:global(.provider-model-dialog > .el-dialog__body) { min-height: 0; overflow: auto; }
:global(.provider-model-editor.web-agent-form-dialog) { margin-top: 152px; max-height: calc(100dvh - 176px); }
</style>
