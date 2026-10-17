<script setup lang="ts">
/**
 * 技能管理页：基于后端 Skill CRUD 契约（`/skills` + `/skills/page` + 单条 PATCH/DELETE，
 * `SkillRead` 行字段 name/description/content_hash/version/created_by）的管理视图。
 *
 * 数据源：`listSkillsPage(query)` 走真实后端（`/skills/page`），返回
 * `PageResult<SkillRow>`；列表 / CRUD 全部走 `@/api/assets` 的函数。
 *
 * 表单（共用 WebAgentFormDialog）：
 * - 创建态（mode='create'）：name / description / body 三个必填字段；
 * - 编辑态（mode='edit'）：name 字段 disabled，自动读取 body 后可编辑正文与描述。
 */
import { onBeforeUnmount, reactive, ref, watch } from 'vue'
import type { FormRules } from 'element-plus'
import { Search } from '@element-plus/icons-vue'

import WebAgentFormDialog from '@/components/WebAgentFormDialog.vue'
import { useFormSubmission } from '@/composables/useFormSubmission'
import WebAgentResourceGrid from '@/components/WebAgentResourceGrid.vue'
import WebAgentFormSection from '@/components/WebAgentFormSection.vue'
import SkillResourceCard from './SkillResourceCard.vue'
import { usePagination } from '@/composables/usePagination'
import SkillContentDialog from '@/views/skill/SkillContentDialog.vue'
import SkillGenerateDialog from '@/views/skill/SkillGenerateDialog.vue'
import SkillRefreshReportDialog from '@/views/skill/SkillRefreshReportDialog.vue'
import SkillWorkspaceSyncDialog from '@/views/skill/SkillWorkspaceSyncDialog.vue'
import {
  applySkillWorkspaceSync,
  createSkill,
  deleteSkill,
  getSkillContent,
  listSkillsPage,
  patchSkill,
  planSkillWorkspaceSync,
  refreshAllSkills,
  refreshSkill,
  type SkillCreatePayload,
  type SkillPatchPayload,
  type SkillRefreshReport,
  type SkillRow,
  type SkillSyncReport,
} from '@/api/assets'
import { useConfirm } from '@/composables/useConfirm'
import { notifySuccess } from '@/utils/notify'
import type { PageQuery, PageResult } from '@/types'

/** Skill 名规则：与后端 `_name_field` 共享（与 SubAgent/AgentApp/McpServer 一致） */
const NAME_RE = /^[a-z0-9][a-z0-9_-]*$/

/** 表格数据源：直接透传到 listSkillsPage，由后端做分页 / 关键字过滤 */
async function api(query: PageQuery): Promise<PageResult<SkillRow>> {
  return listSkillsPage(query)
}

const keyword = ref('')
/**
 * 表格 query 载荷：仅在 300ms 防抖命中后才整体替换引用，
 * 让 WebAgentTable 内部的 deep watch 只在关键字真正变化时触发 fetchData。
 * 如果直接写 `:query="{ keyword: debouncedKeyword }"`，Vue 每次 render
 * 都会创建新对象字面量，触发额外 fetch。
 */
const queryPayload = ref<Record<string, unknown>>({ keyword: '' })
let debounceTimer: ReturnType<typeof setTimeout> | null = null
watch(keyword, (value) => {
  if (debounceTimer !== null) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    queryPayload.value = { keyword: value }
    debounceTimer = null
  }, 300)
})

const { rows, total, page, pageSize, loading, error, setPage, setPageSize, refresh } = usePagination({ api, query: queryPayload })
let disposed = false
const dialogRef = ref<InstanceType<typeof WebAgentFormDialog>>()
const dialogVisible = ref(false)
const formSubmission = useFormSubmission(dialogRef, dialogVisible)
const editingName = ref<string | null>(null)
const bodyLoading = ref(false)
let contentGeneration = 0
let bodyRevision = 0
watch(() => dialogRef.value?.getForm().body, () => { bodyRevision++ }, { flush: 'sync' })
watch(dialogVisible, visible => {
  if (!visible) { contentGeneration++; bodyLoading.value = false; generateDialogVisible.value = false }
}, { flush: 'sync' })
onBeforeUnmount(() => { disposed = true; contentGeneration++; reportGeneration++; syncGeneration++; if (debounceTimer !== null) clearTimeout(debounceTimer) })

/** 查看正文弹窗状态 */
const contentDialogVisible = ref(false)
const contentDialogName = ref<string | null>(null)

/** 自动生成正文弹窗状态 */
const generateDialogVisible = ref(false)
const generationHint = ref('')
let generationSnapshot: { target: string | null; generation: number; revision: number } | null = null

/** 磁盘同步报告弹窗状态：report 先写入再开弹窗（v-if 保证弹窗拿到非空报告） */
const refreshDialogVisible = ref(false)
const refreshReport = ref<SkillRefreshReport | null>(null)

const refreshingAll = ref(false)
const syncing = reactive<Record<string, number>>(Object.create(null))
let reportGeneration = 0
let syncSequence = 0
const syncDialogVisible = ref(false)
const syncReport = ref<SkillSyncReport | null>(null)
const syncMode = ref<'preview' | 'applied'>('preview')
const syncPlanning = ref(false)
const syncApplying = ref(false)
let syncGeneration = 0
watch(syncDialogVisible, visible => { if (!visible) { syncGeneration++; syncApplying.value = false; syncPlanning.value = false } }, {flush:'sync'})
async function handleRefreshAll(): Promise<void> {
  if (refreshingAll.value) return
  const request = ++reportGeneration
  refreshingAll.value = true
  try {
    const report = await refreshAllSkills()
    if (!disposed && request === reportGeneration) { refreshReport.value = report; refreshDialogVisible.value = true }
  } catch { /* request layer owns error notification */ }
  finally { if (!disposed) refreshingAll.value = false }
}
async function handleRefreshRow(row: SkillRow): Promise<void> {
  if (syncing[row.name]) return
  const token = ++syncSequence
  const request = ++reportGeneration
  syncing[row.name] = token
  try {
    const report = await refreshSkill(row.name)
    if (!disposed && request === reportGeneration) { refreshReport.value = report; refreshDialogVisible.value = true }
  } catch { /* request layer owns error notification */ }
  finally { if (!disposed && syncing[row.name] === token) delete syncing[row.name] }
}
async function handleWorkspaceSyncPreview(): Promise<void> {
  if (syncPlanning.value || syncApplying.value) return
  const request = ++syncGeneration
  syncPlanning.value = true
  try {
    const report = await planSkillWorkspaceSync()
    if (!disposed && request === syncGeneration) { syncReport.value = report; syncMode.value = 'preview'; syncDialogVisible.value = true }
  } catch { /* retain the previous report on failure */ }
  finally { if (!disposed && request === syncGeneration) syncPlanning.value = false }
}
async function handleWorkspaceSyncApply(): Promise<void> {
  if (syncApplying.value || !syncDialogVisible.value || syncMode.value !== 'preview') return
  const request = ++syncGeneration
  syncApplying.value = true
  try {
    const report = await applySkillWorkspaceSync()
    if (disposed || request !== syncGeneration || !syncDialogVisible.value) return
    syncReport.value = report
    syncMode.value = 'applied'
    void refresh()
    notifySuccess(`目录对账完成：重建 ${report.rewritten} / 导入 ${report.imported} / 无效 ${report.invalid}`)
  } catch { /* preserve preview so an explicit retry remains possible */ }
  finally { if (!disposed && request === syncGeneration) syncApplying.value = false }
}
/** 创建场景下当前填写的 description（用于「自动生成」按钮回填 LLM 输入） */
const currentDescription = ref('')

interface SkillFormShape {
  name: string
  description: string
  body: string
}

/** WebAgentFormDialog.open() 不传 data 时为 {}，故字段全部 optional */
type SubmitFormShape = Partial<SkillFormShape>

const rules: FormRules = {
  name: [
    { required: true, message: '请输入技能名称', trigger: 'blur' },
    {
      pattern: NAME_RE,
      message: '以小写字母或数字开头，后续仅含小写字母/数字/下划线/连字符',
      trigger: 'blur',
    },
    { max: 64, message: '名称长度不能超过 64 个字符', trigger: 'blur' },
  ],
  description: [{ required: true, message: '请输入描述', trigger: 'blur' }],
  body: [{ required: true, message: '请输入 SKILL.md 正文', trigger: 'blur' }],
}

function handleCreate(): void {
  contentGeneration++
  bodyLoading.value = false
  generationHint.value = ''
  editingName.value = null
  currentDescription.value = ''
  formSubmission.open()
}

/**
 * 打开编辑弹窗：先开弹窗并显示独立加载提示（正文值为空），再异步拉 body 内容回填，
 * 避免大段 markdown 一次性手动复制到表单。错误由统一拦截器提示。
 */
async function handleEdit(row: SkillRow): Promise<void> {
  const request = ++contentGeneration
  generationHint.value = ''
  generateDialogVisible.value = false
  bodyLoading.value = true
  editingName.value = row.name
  currentDescription.value = row.description
  formSubmission.open({
    name: row.name,
    description: row.description,
    body: '',
  } satisfies SkillFormShape)
  const revision = bodyRevision
  const canApply = () => request === contentGeneration && dialogVisible.value && revision === bodyRevision
  try {
    const content = await getSkillContent(row.name)
    const form = dialogRef.value?.getForm()
    if (form && canApply()) {
      // This load is not a user edit. Advance an active generator's snapshot only
      // when it still describes this untouched draft before the programmatic fill.
      const snapshot = generationSnapshot
      const followsLoad = snapshot?.generation === request && snapshot.revision === bodyRevision
      form.body = content.content
      if (snapshot && followsLoad) snapshot.revision = bodyRevision
    }
  } catch {
    // 拉取失败：清空 body 让用户手动重试（错误提示已由全局拦截器弹）
    const form = dialogRef.value?.getForm()
    if (form && canApply()) {
      form.body = ''
    }
  } finally {
    if (request === contentGeneration && dialogVisible.value) bodyLoading.value = false
  }
}

/** 打开 LLM 草稿生成弹窗：把当前 description 输入回填给生成弹窗 */
function handleOpenGenerate(currentDesc: string): void {
  currentDescription.value = (currentDesc ?? '').trim()
  generationHint.value = ''
  generationSnapshot = { target: editingName.value, generation: contentGeneration, revision: bodyRevision }
  generateDialogVisible.value = true
}

/**
 * LLM 草稿生成成功回调：把 draft 写入创建弹窗的 body 字段。
 * 通过 WebAgentFormDialog.getForm() 拿到的 reactive form 引用直接赋值，
 * 配合 v-model="form.body" 的双向绑定立即触发 textarea 重渲染。
 */
function handleGenerateDraft(draft: string): void {
  const snapshot = generationSnapshot
  if (!snapshot || !dialogVisible.value || snapshot.target !== editingName.value || snapshot.generation !== contentGeneration) return
  if (snapshot.revision !== bodyRevision) { generationHint.value = '正文已修改，已保留当前草稿；请确认后重新生成。'; return }
  const form = dialogRef.value?.getForm()
  if (form) form.body = draft
}
async function handleGenerate(row: SkillRow): Promise<void> {
  const reading = handleEdit(row)
  const request = contentGeneration
  await reading
  if (!disposed && request === contentGeneration && dialogVisible.value && editingName.value === row.name) handleOpenGenerate(String(dialogRef.value?.getForm().description ?? row.description))
}

function handleViewContent(row: SkillRow): void {
  contentDialogName.value = row.name
  contentDialogVisible.value = true
}

async function handleSubmit(data: Record<string, unknown>): Promise<void> {
  const form = data as unknown as SubmitFormShape
  const name = (form.name ?? '').trim()
  const description = (form.description ?? '').trim()
  const body = (form.body ?? '').trim()

  // 必填守卫（WebAgentFormDialog.validate 已拦截，这里双保险）— 静默丢弃
  if (!name || !description) {
    return
  }
  // 创建态与编辑态都要求 body 非空；空字符串表示「加载失败 + 用户未填写」场景
  if (!body) {
    return
  }

  const submission = formSubmission.begin()
  try {
    if (editingName.value !== null) {
      // 编辑：name 不可改，同时更新 description + body（与后端 PATCH 语义一致；
      // description 与 body 至少传一项避免后端 422 "nothing to update"）
      const payload: SkillPatchPayload = { description, body }
      await patchSkill(editingName.value, payload)
    } else {
      const payload: SkillCreatePayload = { name, description, body }
      await createSkill(payload)
    }
  } finally {
    submission.finish()
  }

  if (!submission.isCurrent()) return
  dialogRef.value?.close()
  notifySuccess(`已保存：${name}`)
  void refresh()
}

function handleDelete(row: SkillRow): void {
  const confirmAndDelete = useConfirm(
    `确定删除技能「${row.name}」吗？该操作不可恢复，并将清理该技能的所有用户副本。`,
    async () => {
      await deleteSkill(row.name)
    },
    { title: '删除技能', successMessage: '已删除' },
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
        <h1 class="page-view__title">技能管理</h1>
        <p class="page-view__desc">维护 Agent 可调用的技能资产。</p>
      </div>
      <div class="page-view__actions">
        <el-button class="app-btn app-btn--primary" @click="handleCreate">
          新建技能
        </el-button>
      </div>
    </header>

    <section class="content-card page-view__body">
      <div class="skill-toolbar">
        <el-input
          v-model="keyword"
          class="skill-toolbar__search"
          placeholder="按名称模糊搜索"
          clearable
        >
          <template #prefix>
            <el-icon><Search /></el-icon>
          </template>
        </el-input>
        <el-button
          class="app-btn app-btn--secondary skill-toolbar__refresh"
          :loading="refreshingAll"
          @click="handleRefreshAll"
        >
          同步磁盘
        </el-button>
        <el-button
          class="app-btn app-btn--secondary skill-toolbar__sync"
          :loading="syncPlanning"
          @click="handleWorkspaceSyncPreview"
        >
          目录对账
        </el-button>
        <el-button class="app-btn app-btn--secondary" :loading="loading" @click="refresh">刷新</el-button>
      </div>

      <WebAgentResourceGrid :loading="loading" :error="error" :has-data="rows.length > 0" :filtered="!!queryPayload.keyword" empty-message="还没有技能，点击新建开始配置。" @retry="refresh">
        <template #create><button type="button" @click="handleCreate">新建技能</button></template>
        <SkillResourceCard v-for="row in rows" :key="row.name" :skill="row" :syncing="!!syncing[row.name]" @edit="handleEdit(row)" @content="handleViewContent(row)" @generate="handleGenerate(row)" @sync="handleRefreshRow(row)" @remove="handleDelete(row)" />
      </WebAgentResourceGrid>
      <el-pagination class="skill-pagination" :current-page="page" :page-size="pageSize" :total="total" layout="total, sizes, prev, pager, next" @current-change="setPage" @size-change="setPageSize" />
    </section>

    <WebAgentFormDialog
      ref="dialogRef"
      v-model="dialogVisible"
      :title="editingName === null ? '新建技能' : '编辑技能'"
      :rules="rules"
      @submit="handleSubmit"
    >
      <template #default="{ form, mode }">
        <WebAgentFormSection title="基础信息">
        <el-form-item label="名称" prop="name">
          <el-input
            v-model="form.name"
            placeholder="请输入技能名称"
            :disabled="mode === 'edit'"
          />
        </el-form-item>
        <el-form-item label="描述" prop="description">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="2"
            placeholder="请输入技能描述"
          />
        </el-form-item>
        </WebAgentFormSection>
        <WebAgentFormSection title="正文与生成">
        <el-form-item label="正文" prop="body">
          <p v-if="generationHint" class="app-form-help" role="status">{{ generationHint }}</p>
          <p v-if="bodyLoading" class="app-form-help" role="status">正文加载中，可直接填写正文。</p>
          <div class="skill-body-toolbar">
            <span class="skill-body-toolbar__tip">
              {{ mode === 'create'
                ? '直接填写正文，或由 LLM 起草一份草稿后再修改'
                : '修改正文内容，或由 LLM 重新起草（会覆盖当前正文）' }}
            </span>
            <el-button
              class="app-btn app-btn--secondary skill-body-toolbar__btn"
              size="small"
              @click="handleOpenGenerate(form.description as string)"
            >
              自动生成
            </el-button>
          </div>
          <el-input
            v-model="form.body"
            type="textarea"
            :rows="12"
            placeholder="请输入 SKILL.md 正文（Markdown 格式）"
          />
        </el-form-item>
        </WebAgentFormSection>
      </template>
    </WebAgentFormDialog>

    <SkillContentDialog
      v-if="contentDialogName"
      v-model="contentDialogVisible"
      :name="contentDialogName"
    />

    <SkillGenerateDialog
      v-model="generateDialogVisible"
      :description="currentDescription"
      @generated="handleGenerateDraft"
    />

    <SkillRefreshReportDialog
      v-if="refreshReport"
      v-model="refreshDialogVisible"
      :report="refreshReport"
    />

    <SkillWorkspaceSyncDialog
      v-if="syncReport"
      v-model="syncDialogVisible"
      :report="syncReport"
      :mode="syncMode"
      :applying="syncApplying"
      @apply="handleWorkspaceSyncApply"
    />
  </div>
</template>

<style scoped>
.skill-name {
  font-weight: 600;
  color: var(--color-text-primary);
}
.skill-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  justify-content: flex-start;
  margin-bottom: 16px;
}
.skill-toolbar__search {
  width: min(280px, 100%);
}
.skill-toolbar__refresh {
  margin-left: 0;
}
.skill-toolbar__sync {
  margin-left: 0;
}
.skill-body-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
}
.skill-body-toolbar__btn {
  /* 紧凑按钮尺寸，避免占用正文编辑区视觉重心 */
}
.skill-body-toolbar__tip {
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.4;
}
.skill-pagination { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; margin-top: 16px; }
</style>
