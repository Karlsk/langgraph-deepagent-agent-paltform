<script setup lang="ts">
import { ref } from 'vue'

interface Props {
  json: string
  filename: string
}

const props = defineProps<Props>()

const visible = ref(false)
const copyFailed = ref(false)

function open(): void {
  copyFailed.value = false
  visible.value = true
}
function close(): void {
  visible.value = false
}
function onDialogInput(value: unknown): void {
  if (value !== true) close()
}
async function copy(): Promise<void> {
  try {
    await navigator.clipboard.writeText(props.json)
    copyFailed.value = false
  } catch {
    copyFailed.value = true
  }
}
function download(): void {
  const blob = new Blob([props.json], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = props.filename
  anchor.click()
  URL.revokeObjectURL(url)
}
defineExpose({ open, close })
</script>

<template>
  <el-dialog
    :model-value="visible"
    title="DSL 预览"
    width="760px"
    :close-on-click-modal="true"
    @update:model-value="onDialogInput"
  >
    <pre class="dsl-preview" data-testid="workflow-preview">{{ json }}</pre>
    <p v-if="copyFailed" class="dsl-preview__error" role="alert">复制失败，请手动选择文本复制。</p>
    <template #footer>
      <button type="button" class="app-btn app-btn--secondary" data-testid="dsl-copy-button" @click="copy">复制</button>
      <button type="button" class="app-btn app-btn--secondary" data-testid="dsl-download-button" @click="download">下载</button>
      <button type="button" class="app-btn app-btn--primary" data-testid="dsl-close-button" @click="close">关闭</button>
    </template>
  </el-dialog>
</template>

<style scoped>
.dsl-preview {
  max-height: 60vh;
  margin: 0;
  overflow: auto;
  padding: 12px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  font-family: monospace;
  font-size: 12px;
}
.dsl-preview__error { margin: 8px 0 0; font-size: 12px; color: var(--color-danger-600); }
</style>
