<script setup lang="ts">
import { ref } from 'vue'

const emit = defineEmits<{ import: [text: string] }>()

const visible = ref(false)
const text = ref('')
const error = ref('')

function open(): void {
  text.value = ''
  error.value = ''
  visible.value = true
}
function close(): void {
  visible.value = false
  text.value = ''
  error.value = ''
}
function onDialogInput(value: unknown): void {
  if (value !== true) close()
}
function onConfirm(): void {
  const trimmed = text.value.trim()
  if (!trimmed) {
    error.value = '请粘贴完整的 v2 定义 JSON。'
    return
  }
  try {
    JSON.parse(trimmed)
  } catch {
    error.value = '不是合法 JSON，请检查后重试。'
    return
  }
  const payload = trimmed
  close()
  emit('import', payload)
}
defineExpose({ open, close })
</script>

<template>
  <el-dialog
    :model-value="visible"
    title="导入 DSL"
    width="720px"
    :close-on-click-modal="false"
    @update:model-value="onDialogInput"
  >
    <div class="dsl-import" data-testid="dsl-import-dialog">
      <p class="dsl-import__hint">粘贴完整的 v2 定义 JSON；导入会替换当前画布草稿（不自动保存）。</p>
      <textarea
        v-model="text"
        class="dsl-import__text"
        data-testid="dsl-import-text"
        spellcheck="false"
        placeholder='{"schema_version": 2, ...}'
      />
      <p v-if="error" class="dsl-import__error" data-testid="dsl-import-error" role="alert">{{ error }}</p>
    </div>
    <template #footer>
      <button type="button" class="app-btn app-btn--secondary" data-testid="dsl-import-cancel" @click="close">取消</button>
      <button type="button" class="app-btn app-btn--primary" data-testid="dsl-import-confirm" @click="onConfirm">导入</button>
    </template>
  </el-dialog>
</template>

<style scoped>
.dsl-import { display: flex; flex-direction: column; gap: 8px; }
.dsl-import__hint { margin: 0; font-size: 12px; color: var(--color-text-secondary); }
.dsl-import__text {
  min-height: 280px;
  padding: 10px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  font-family: monospace;
  font-size: 12px;
  resize: vertical;
}
.dsl-import__error { margin: 0; font-size: 12px; color: var(--color-danger-600); }
</style>
