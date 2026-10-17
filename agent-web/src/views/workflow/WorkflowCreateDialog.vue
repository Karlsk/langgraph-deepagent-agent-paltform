<script lang="ts">
/** 创建弹窗交给设计器的初始文档字段（经路由 query 传递）。 */
export interface WorkflowCreateInit {
  workflowId: string
  kind: 'task' | 'chat'
  name: string
  description: string
}
</script>

<script setup lang="ts">
/**
 * 新建工作流弹窗：类型卡选 + 名称 + 描述 + 自动 slug 的 Workflow ID。
 *
 * 提交前用 listWorkflows() 做 ID 存在性预检——PUT /workflows/{id} 是全量替换语义，
 * 撞名会静默覆盖既有工作流，所以冲突必须在进设计器之前拦下。
 */
import { ref, watch } from 'vue'
import type { FormRules } from 'element-plus'

import WebAgentFormDialog from '@/components/WebAgentFormDialog.vue'
import { useFormSubmission } from '@/composables/useFormSubmission'
import { listWorkflows } from '@/api/workflow'
import { notifyError } from '@/utils/notify'

const emit = defineEmits<{ created: [init: WorkflowCreateInit] }>()

/** 与后端 store._WORKFLOW_ID_RE 一致（app/workflow/store.py）。 */
const ID_RE = /^[A-Za-z0-9_-]{1,64}$/

const KINDS = [
  { value: 'task', label: '任务型', hint: '一次性执行并返回结果，可被试运行与 HTTP 调用' },
  { value: 'chat', label: '对话型', hint: '经已发布 AgentApp 会话运行，支持多轮历史' },
] as const

const dialogRef = ref<InstanceType<typeof WebAgentFormDialog>>()
const visible = ref(false)
const formSubmission = useFormSubmission(dialogRef, visible)
const idTouched = ref(false)
let stopNameWatch: (() => void) | null = null

const rules: FormRules = {
  name: [
    { required: true, message: '请填写名称', trigger: 'blur' },
    { max: 64, message: '名称不超过 64 个字符', trigger: 'blur' },
  ],
  workflow_id: [
    { required: true, message: '请填写 Workflow ID', trigger: 'blur' },
    { pattern: ID_RE, message: 'ID 只能包含字母、数字、下划线和短横线（1-64 位）', trigger: 'blur' },
  ],
  description: [{ max: 512, message: '描述不超过 512 个字符', trigger: 'blur' }],
}

function slug(name: string): string {
  const base = name
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 48)
  const suffix = Math.random().toString(36).slice(2, 6)
  return base ? `${base}_${suffix}` : `workflow_${suffix}`
}

function open(): void {
  stopNameWatch?.()
  idTouched.value = false
  formSubmission.open()
  const form = dialogRef.value?.getForm()
  if (!form) return
  form.kind = 'task'
  form.name = ''
  form.workflow_id = ''
  form.description = ''
  stopNameWatch = watchName(form)
}

/** 名称变化时同步 slug，用户手改过 ID 后不再覆盖。 */
function watchName(form: Record<string, unknown>): () => void {
  return watch(
    () => form.name as string,
    (name) => {
      if (!idTouched.value) form.workflow_id = slug(name ?? '')
    },
  )
}

async function onSubmit(data: Record<string, unknown>): Promise<void> {
  const dialog = dialogRef.value
  if (!dialog) return
  const submission = formSubmission.begin()
  const workflowId = String(data.workflow_id ?? '').trim()
  const kind: 'task' | 'chat' = data.kind === 'chat' ? 'chat' : 'task'
  const name = String(data.name ?? '').trim()
  const description = String(data.description ?? '').trim()
  try {
    const existing = await listWorkflows()
    if (!submission.isCurrent()) return
    if (existing.some((row) => row.workflow_id === workflowId)) {
      notifyError(`Workflow ID「${workflowId}」已存在；保存会整体覆盖同名工作流，请换一个 ID`)
      submission.finish()
      return
    }
  } catch {
    // 预检失败不阻断：错误提示由统一请求层承担，保存时后端仍会拒绝冲突。
  }
  if (!submission.isCurrent()) return
  submission.finish()
  visible.value = false
  emit('created', { workflowId, kind, name, description })
}

defineExpose({ open })
</script>

<template>
  <WebAgentFormDialog
    ref="dialogRef"
    v-model="visible"
    title="新建工作流"
    width="620px"
    :rules="rules"
    @submit="onSubmit"
  >
    <template #default="{ form }">
      <el-form-item label="类型" prop="kind">
        <div class="workflow-create__kinds">
          <button
            v-for="item in KINDS"
            :key="item.value"
            type="button"
            class="workflow-create__kind"
            :class="{ 'is-active': form.kind === item.value }"
            :data-testid="`create-kind-${item.value}`"
            :aria-pressed="form.kind === item.value"
            @click="form.kind = item.value"
          >
            <strong>{{ item.label }}</strong>
            <span>{{ item.hint }}</span>
          </button>
        </div>
      </el-form-item>
      <el-form-item label="名称" prop="name">
        <el-input v-model="form.name" data-testid="create-name" maxlength="64" placeholder="例如：SDN 巡检流" />
      </el-form-item>
      <el-form-item label="Workflow ID" prop="workflow_id">
        <el-input
          v-model="form.workflow_id"
          data-testid="create-workflow-id"
          maxlength="64"
          placeholder="字母、数字、下划线或短横线"
          @input="idTouched = true"
        />
        <p class="workflow-create__hint">由名称自动生成，可手改；保存后不可重命名。</p>
      </el-form-item>
      <el-form-item label="描述" prop="description">
        <el-input
          v-model="form.description"
          data-testid="create-description"
          type="textarea"
          :rows="3"
          maxlength="512"
          placeholder="这个工作流解决什么问题？"
        />
      </el-form-item>
    </template>
  </WebAgentFormDialog>
</template>

<style scoped>
.workflow-create__kinds { display: flex; gap: 10px; width: 100%; }
.workflow-create__kind {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 4px;
  padding: 10px 12px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  text-align: left;
  cursor: pointer;
}
.workflow-create__kind strong { color: var(--color-text-primary); font-size: 13px; }
.workflow-create__kind span { color: var(--color-text-tertiary); font-size: 12px; line-height: 1.4; }
.workflow-create__kind.is-active {
  border-color: var(--color-primary-500);
  background: var(--color-primary-50);
}
.workflow-create__hint { margin: 4px 0 0; color: var(--color-text-tertiary); font-size: 12px; }
</style>
