<script setup lang="ts">
import { ref } from 'vue'
import type { SecretRefDTO } from '@/workflow/v2Model'

interface Props {
  secrets: Record<string, SecretRefDTO>
  readonly?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  readonly: false,
})

const emit = defineEmits<{ patch: [value: Record<string, SecretRefDTO>] }>()

const visible = ref(false)
/** null = 表单收起；'' = 新增；非空 = 编辑该名称的引用。 */
const editingName = ref<string | null>(null)
const formName = ref('')
const formSource = ref<'env' | 'provider'>('env')
const formRef = ref('')
const error = ref('')

function safeSecrets(source: Record<string, SecretRefDTO> = props.secrets): Record<string, SecretRefDTO> | null {
  const cleaned: Record<string, SecretRefDTO> = {}
  for (const [name, ref] of Object.entries(source)) {
    if (!ref || typeof ref !== 'object' || Object.keys(ref).some((key) => key !== 'env' && key !== 'provider')) return null
    if (typeof ref.env === 'string' && ref.env && !ref.provider) cleaned[name] = { env: ref.env }
    else if (typeof ref.provider === 'string' && ref.provider && !ref.env) cleaned[name] = { provider: ref.provider }
    else return null
  }
  return cleaned
}
function resetForm(): void {
  editingName.value = null
  formName.value = ''
  formSource.value = 'env'
  formRef.value = ''
  error.value = ''
}
function open(): void {
  resetForm()
  visible.value = true
}
function close(): void {
  visible.value = false
  resetForm()
}
function startAdd(): void {
  editingName.value = ''
  formName.value = ''
  formSource.value = 'env'
  formRef.value = ''
  error.value = ''
}
function startEdit(name: string): void {
  const secret = props.secrets[name]
  if (!secret) return
  editingName.value = name
  formName.value = name
  if (secret.env) { formSource.value = 'env'; formRef.value = secret.env }
  else if (secret.provider) { formSource.value = 'provider'; formRef.value = secret.provider }
  error.value = ''
}
function remove(name: string): void {
  if (props.readonly) return
  const source = { ...props.secrets }
  delete source[name]
  const next = safeSecrets(source)
  if (!next) { error.value = '现有引用数据无效，请先在 workflow-json 中修正。'; return }
  emit('patch', next)
  if (editingName.value === name) resetForm()
}
function commit(): void {
  const name = formName.value.trim()
  const reference = formRef.value.trim()
  if (!name || !reference || props.readonly) return
  if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(name)) { error.value = '名称需以字母或下划线开头，仅含字母、数字、下划线'; return }
  if (name in props.secrets && name !== editingName.value) { error.value = '已存在同名引用'; return }
  const base = { ...props.secrets }
  if (editingName.value) delete base[editingName.value]
  const next = safeSecrets(base)
  if (!next) { error.value = '现有引用数据无效，请先在 workflow-json 中修正。'; return }
  emit('patch', { ...next, [name]: { [formSource.value]: reference } })
  resetForm()
}
function onDialogInput(value: unknown): void {
  if (value !== true) close()
}
defineExpose({ open, close })
</script>

<template>
  <el-dialog
    :model-value="visible"
    title="Secrets 引用"
    width="560px"
    :close-on-click-modal="false"
    @update:model-value="onDialogInput"
  >
    <div class="workflow-secrets" data-testid="workflow-secrets-dialog" data-workflow-draft>
      <p class="workflow-secrets__note">仅配置环境变量名或 provider 引用；值不入库，运行时由宿主环境变量注入。</p>

      <ul v-if="Object.keys(secrets).length" class="workflow-secrets__list">
        <li v-for="(secret, name) in secrets" :key="name" :data-testid="`secret-row-${name}`" class="workflow-secrets__item">
          <span class="workflow-secrets__name">{{ name }}</span>
          <span class="workflow-secrets__badge" :data-testid="`secret-source-${name}`">{{ secret?.env ? 'env' : secret?.provider ? 'provider' : '无效引用' }}</span>
          <code class="workflow-secrets__ref">{{ secret?.env ?? secret?.provider ?? '' }}</code>
          <button v-if="!readonly" type="button" class="app-btn app-btn--secondary" :data-testid="`secret-edit-${name}`" @click="startEdit(String(name))">编辑</button>
          <button v-if="!readonly" type="button" class="app-btn app-btn--danger" :data-testid="`secret-delete-${name}`" @click="remove(String(name))">删除</button>
        </li>
      </ul>
      <p v-else class="workflow-secrets__empty" data-testid="secret-empty">尚未配置任何 Secrets 引用。</p>

      <button v-if="!readonly && editingName === null" type="button" class="app-btn app-btn--secondary" data-testid="secret-add-button" @click="startAdd">新增引用</button>
      <fieldset v-if="!readonly && editingName !== null" class="workflow-secrets__form" :disabled="readonly">
        <legend>{{ editingName ? `编辑 ${editingName}` : '新增引用' }}</legend>
        <label>名称 <input data-testid="secret-name" v-model="formName" placeholder="API_TOKEN" /></label>
        <label>来源 <select data-testid="secret-source" v-model="formSource"><option value="env">env</option><option value="provider">provider</option></select></label>
        <label>引用 <input data-testid="secret-ref" v-model="formRef" placeholder="环境变量名或 provider 名称" /></label>
        <p v-if="error" class="workflow-secrets__error" data-testid="secret-error" role="alert">{{ error }}</p>
        <button type="button" class="app-btn app-btn--primary" data-testid="secret-form-confirm" @click="commit">{{ editingName ? '保存修改' : '添加' }}</button>
        <button type="button" class="app-btn app-btn--secondary" data-testid="secret-form-cancel" @click="resetForm">取消</button>
      </fieldset>
    </div>
    <template #footer>
      <button type="button" class="app-btn app-btn--primary" data-testid="secrets-close" @click="close">关闭</button>
    </template>
  </el-dialog>
</template>

<style scoped>
.workflow-secrets { display: flex; flex-direction: column; gap: 12px; }
.workflow-secrets__note { margin: 0; font-size: 12px; color: var(--color-text-secondary); }
.workflow-secrets__list { display: flex; flex-direction: column; gap: 6px; margin: 0; padding: 0; list-style: none; }
.workflow-secrets__item { display: flex; align-items: center; gap: 8px; padding: 6px 8px; border: 1px solid var(--color-border-default); border-radius: var(--radius-md); }
.workflow-secrets__name { min-width: 96px; font-weight: 600; font-size: 13px; }
.workflow-secrets__badge { padding: 1px 8px; border-radius: var(--radius-sm); background: var(--color-bg-subtle); color: var(--color-text-secondary); font-size: 12px; }
.workflow-secrets__ref { flex: 1; overflow: hidden; font-size: 12px; text-overflow: ellipsis; white-space: nowrap; }
.workflow-secrets__empty { margin: 0; font-size: 13px; color: var(--color-text-tertiary); }
.workflow-secrets__form { display: flex; flex-direction: column; gap: 8px; margin: 0; padding: 12px; border: 1px solid var(--color-border-default); border-radius: var(--radius-md); }
.workflow-secrets__form label { display: flex; align-items: center; gap: 8px; font-size: 13px; }
.workflow-secrets__form input, .workflow-secrets__form select { flex: 1; padding: 4px 8px; border: 1px solid var(--color-border-control); border-radius: var(--radius-md); }
.workflow-secrets__error { margin: 0; font-size: 12px; color: var(--color-danger-600); }
</style>
