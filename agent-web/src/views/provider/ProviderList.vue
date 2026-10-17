<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import type { FormRules } from 'element-plus'
import { Delete } from '@element-plus/icons-vue'
import { useRouter } from 'vue-router'

import WebAgentFormDialog from '@/components/WebAgentFormDialog.vue'
import { useFormSubmission } from '@/composables/useFormSubmission'
import WebAgentResourceGrid from '@/components/WebAgentResourceGrid.vue'
import ProviderResourceCard from './ProviderResourceCard.vue'
import { usePagination } from '@/composables/usePagination'
import ProviderModelDialog from '@/views/provider/ProviderModelDialog.vue'
import {
  createProvider,
  deleteProvider,
  listProvidersPage,
  testProviderConnection,
  updateProvider,
  type ProviderCreatePayload,
  type ProviderRowWithMeta,
  type ProviderType,
} from '@/api/provider'
import { useConfirm } from '@/composables/useConfirm'
import { notifySuccess, notifyWarning } from '@/utils/notify'
import type { PageQuery, PageResult } from '@/types'

/** Provider / Model 资源类型枚举（与 SQLModel Provider.type 字段对齐） */
const PROVIDER_TYPES: ProviderType[] = [
  'OPENAI',
  'ANTHROPIC',
  'OLLAMA',
  'OPENAI_COMPATIBLE',
]

/** 类型枚举到中文标签的映射（仅前端展示用） */
const TYPE_LABELS: Record<ProviderType, string> = {
  OPENAI: 'OpenAI',
  ANTHROPIC: 'Anthropic',
  OLLAMA: 'Ollama',
  OPENAI_COMPATIBLE: 'OpenAI 兼容',
}

let listRequest = 0

/** 表格数据源：直接透传到 listProvidersPage，由后端做分页 / 关键字过滤 */
async function api(query: PageQuery): Promise<PageResult<ProviderRowWithMeta>> {
  const request = ++listRequest
  return listProvidersPage(query, () => !disposed && request === listRequest)
}

/** 跳转提供商回收站（软删墓碑 + 硬删除逃生口） */
function goTrash(): void {
  void router.push('/llm/trash')
}

const router = useRouter()
const keyword = ref('')
const debouncedKeyword = ref('')
let keywordTimer: ReturnType<typeof setTimeout> | undefined
watch(keyword, value => {
  clearTimeout(keywordTimer)
  keywordTimer = setTimeout(() => { debouncedKeyword.value = value.trim() }, 300)
})
const { rows, total, page, pageSize, loading, error, setPage, setPageSize, refresh } = usePagination({ api, query: () => ({ keyword: debouncedKeyword.value || undefined }) })
let disposed = false
let probeSequence = 0
const probes = ref(new Map<number, { token: number; snapshot: string }>())
function configSnapshot(row: ProviderRowWithMeta): string {
  const p = row.provider
  return JSON.stringify([p.id, p.name, p.type, p.base_url, p.enabled, p.api_key_masked, p.updated_at])
}
function invalidateProbe(id: number): void { probes.value.delete(id) }
watch(rows, currentRows => {
  for (const row of currentRows) {
    for (const [id, probe] of probes.value) {
      const identity = JSON.parse(probe.snapshot) as unknown[]
      if ((id === row.provider.id || identity[1] === row.provider.name) && probe.snapshot !== configSnapshot(row)) invalidateProbe(id)
    }
  }
}, { flush: 'sync' })
onBeforeUnmount(() => { disposed = true; clearTimeout(keywordTimer); probes.value.clear() })
const dialogRef = ref<InstanceType<typeof WebAgentFormDialog>>()
const dialogVisible = ref(false)
const formSubmission = useFormSubmission(dialogRef, dialogVisible)
const editingName = ref<string | null>(null)

/** ProviderModelDialog 状态：保存当前弹窗对应的 provider 名 + 类型，控制弹窗可见性 */
const modelDialogVisible = ref(false)
const modelDialogProviderName = ref<string | null>(null)
const modelDialogProviderType = ref<ProviderType | null>(null)
function handleManageModels(row: ProviderRowWithMeta): void {
  modelDialogProviderName.value = row.provider.name
  modelDialogProviderType.value = row.provider.type
  modelDialogVisible.value = true
}

interface ProviderFormShape {
  name: string
  type: ProviderType
  base_url: string
  /** 编辑态下空字符串表示"保留原值"；非空 = 替换 */
  api_key: string
}

/** 表单提交时的部分字段：WebAgentFormDialog.open() 不传 data 时为 {}，字段 optional */
type SubmitFormShape = Partial<ProviderFormShape>

const rules: FormRules = {
  name: [{ required: true, message: '请输入提供商名称', trigger: 'blur' }],
  type: [{ required: true, message: '请选择类型', trigger: 'change' }],
  base_url: [{ required: true, message: '请输入 Base URL', trigger: 'blur' }],
}

/** 弹窗内的 api_key 校验：在 WebAgentFormDialog.validate 后由 handleSubmit 二次校验 */
function handleCreate(): void {
  editingName.value = null
  formSubmission.open()
}

function handleEdit(row: ProviderRowWithMeta): void {
  invalidateProbe(row.provider.id)
  editingName.value = row.provider.name
  // 编辑回填：name/type/base_url 直接来自行；api_key 留空 → 提交时省略 auth_config
  formSubmission.open({
    name: row.provider.name,
    type: row.provider.type,
    base_url: row.provider.base_url,
    api_key: '',
  } satisfies ProviderFormShape)
}

/**
 * 按需连通性探测：调 `/providers/{name}/test` 拿 ConnectionTestResult，
 * 持久化的 health 行已由后端写入 provider_health；前端仅展示结果，
 * 刷新表格从 `/providers/page` 拉最新 health 快照。
 */
async function handleTestConnection(row: ProviderRowWithMeta): Promise<void> {
  if (disposed || !row.provider.enabled || probes.value.has(row.provider.id)) return
  const { id, name } = row.provider
  const token = ++probeSequence
  probes.value.set(id, { token, snapshot: configSnapshot(row) })
  const current = () => !disposed && probes.value.get(id)?.token === token
  try {
    const result = await testProviderConnection(name, current)
    if (!current()) return
    const label = { UP: '正常', DOWN: '不可用', DEGRADED: '缓慢', UNKNOWN: '未探测' }[result.status]
    const latency = result.latency_ms !== null ? `（${result.latency_ms}ms）` : ''
    notifySuccess(`已探测：${label}${latency}`)
    void refresh()
  } catch {
    // Request layer owns current HTTP error notifications.
  } finally {
    if (current()) invalidateProbe(id)
  }
}

async function handleSubmit(data: Record<string, unknown>): Promise<void> {
  // open() 透传空对象或 WebAgentFormDialog 部分填充时字段可能缺失，使用 Partial + 可选链
  const form = data as unknown as SubmitFormShape
  const name = (form.name ?? '').trim()
  const type = form.type
  const baseUrl = (form.base_url ?? '').trim()
  const apiKey = (form.api_key ?? '').trim()

  // 必填字段缺失（WebAgentFormDialog.validate 已拦截，这里双保险）— 静默丢弃
  if (!name || !type || !baseUrl) {
    return
  }

  // 创建时非 OLLAMA 必须提供 api_key（对齐后端 ProviderCreate 校验）
  if (editingName.value === null && type !== 'OLLAMA' && !apiKey) {
    notifyWarning('请输入 API密钥（非 OLLAMA 类型必填）')
    return
  }

  const submission = formSubmission.begin()
  try {
    if (editingName.value !== null) {
      // 编辑：name 不可改，仅修改 type / base_url / auth_config（省略 = 保留）
      const payload: Partial<ProviderCreatePayload> = {
        type,
        base_url: baseUrl,
      }
      // 仅当 api_key 非空时携带，等价于 PATCH 不带 auth_config → 后端保留原值
      if (apiKey) {
        payload.auth_config = { api_key: apiKey }
      }
      await updateProvider(editingName.value, payload, submission.isCurrent)
    } else {
      const payload: ProviderCreatePayload = {
        name,
        type,
        base_url: baseUrl,
        auth_config: apiKey ? { api_key: apiKey } : undefined,
        enabled: true,
      }
      await createProvider(payload, submission.isCurrent)
    }
  } catch {
    return // Current errors are presented by the request interceptor.
  } finally {
    submission.finish()
  }

  if (!submission.isCurrent()) return
  dialogRef.value?.close()
  notifySuccess(`已保存：${name}`)
  void refresh()
}

function handleDelete(row: ProviderRowWithMeta): void {
  invalidateProbe(row.provider.id)
  const confirmAndDelete = useConfirm(
    `确定软删除提供商「${row.provider.name}」吗？可在回收站查看并永久清理。创建同名提供商会自动清理旧数据。`,
    async () => {
      if (disposed) throw new Error('provider page disposed')
      await deleteProvider(row.provider.name, () => !disposed)
      if (disposed) throw new Error('provider page disposed')
    },
    { title: '软删除确认', successMessage: '已软删除' },
  )
  void confirmAndDelete().then((done) => {
    if (done) void refresh()
  })
}

</script>

<template>
  <div class="page-view">
    <header class="page-view__header">
      <div>
        <h1 class="page-view__title">模型提供商管理</h1>
        <p class="page-view__desc">集中管理 LLM 提供商的接入凭证与端点配置。</p>
      </div>
      <div class="page-view__actions">
        <el-button @click="goTrash">
          <el-icon class="provider-trash-icon"><Delete /></el-icon>
          <span>回收站</span>
        </el-button>
        <el-button class="app-btn app-btn--primary" @click="handleCreate">
          新增提供商
        </el-button>
      </div>
    </header>

    <section class="content-card page-view__body">
      <div class="provider-toolbar">
        <el-input v-model="keyword" class="provider-toolbar__search" placeholder="搜索提供商名称" clearable aria-label="搜索提供商名称" />
        <el-button :loading="loading" @click="refresh">刷新</el-button>
      </div>
      <WebAgentResourceGrid :loading="loading" :error="error" :has-data="rows.length > 0" :filtered="Boolean(debouncedKeyword)" empty-message="暂无提供商，请新建提供商。" @retry="refresh">
        <template #create><button type="button" @click="handleCreate">＋ 新增提供商</button></template>
        <ProviderResourceCard v-for="row in rows" :key="row.provider.id" :row="row" :testing="probes.has(row.provider.id)" @models="handleManageModels(row)" @edit="handleEdit(row)" @test="handleTestConnection(row)" @remove="handleDelete(row)" />
      </WebAgentResourceGrid>
      <el-pagination class="provider-pagination" :current-page="page" :page-size="pageSize" :total="total" :page-sizes="[10,20,50]" layout="total, sizes, prev, pager, next" @update:current-page="setPage" @update:page-size="setPageSize" />
    </section>

    <WebAgentFormDialog
      ref="dialogRef"
      v-model="dialogVisible"
      title="提供商信息"
      :rules="rules"
      @submit="handleSubmit"
    >
      <template #default="{ form, mode }">
        <el-form-item label="名称" prop="name">
          <el-input
            v-model="form.name"
            placeholder="请输入提供商名称"
            :disabled="mode === 'edit'"
          />
        </el-form-item>
        <el-form-item label="类型" prop="type">
          <el-select v-model="form.type" placeholder="请选择类型">
            <el-option
              v-for="item in PROVIDER_TYPES"
              :key="item"
              :label="TYPE_LABELS[item]"
              :value="item"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="接入地址" prop="base_url">
          <el-input v-model="form.base_url" placeholder="请输入 Base URL" />
        </el-form-item>
        <el-form-item label="API密钥" prop="api_key">
          <el-input
            v-model="form.api_key"
            placeholder="编辑时留空表示保持不变"
            show-password
          />
        </el-form-item>
      </template>
    </WebAgentFormDialog>

    <ProviderModelDialog
      v-if="modelDialogProviderName && modelDialogProviderType"
      v-model="modelDialogVisible"
      :provider-name="modelDialogProviderName"
      :provider-type="modelDialogProviderType"
    />
  </div>
</template>

<style scoped>
.provider-toolbar { display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 16px; }
.provider-toolbar__search { width: min(280px, 100%); }
.provider-pagination { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; margin-top: 16px; }
</style>
