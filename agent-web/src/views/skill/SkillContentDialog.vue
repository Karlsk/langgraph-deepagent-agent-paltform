<script setup lang="ts">
/**
 * 技能正文查看弹窗：仅展示当前技能的原始 SKILL.md 内容，
 * 不提供编辑入口（编辑 description 用主视图的创建/编辑弹窗）。
 *
 * 数据源：`getSkillContent(name)`（`/skills/{name}/content`），
 * 返回 `{name, content}`；统一请求层已自动解包信封。
 *
 * 打开时机由父组件控制：父组件先 `contentDialogName.value = row.name` 再
 * `contentDialogVisible.value = true`；弹窗 watch modelValue 变化异步拉取。
 * 关闭时清空 content，避免下次打开闪烁旧内容。
 */
import { onBeforeUnmount, ref, watch } from 'vue'

import { getSkillContent } from '@/api/assets'

const props = defineProps<{
  /** v-model 控制显隐 */
  modelValue: boolean
  /** 目标技能名（父组件保证 name 已就绪再开弹窗） */
  name: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

const content = ref('')

const loading = ref(false)
const error = ref(false)
let generation = 0
let disposed = false
onBeforeUnmount(() => { disposed = true; generation++ })
async function fetchContent(): Promise<void> {
  if (!props.modelValue || disposed) return
  const request = ++generation
  const name = props.name
  const current = () => !disposed && props.modelValue && props.name === name && request === generation
  loading.value = true
  error.value = false
  try {
    const result = await getSkillContent(name)
    if (current()) content.value = result.content
  } catch {
    if (current()) error.value = true
  } finally {
    if (current()) loading.value = false
  }
}
watch(() => [props.modelValue, props.name], () => {
  generation++
  content.value = ''
  error.value = false
  loading.value = false
  if (props.modelValue) void fetchContent()
}, { immediate: true, flush: 'sync' })
function handleClose(): void {
  generation++
  loading.value = false
  emit('update:modelValue', false)
}
</script>

<template>
  <el-dialog
    :model-value="props.modelValue"
    title="技能正文"
    width="min(720px, calc(100vw - 32px))"
    :close-on-click-modal="false"
    @update:model-value="handleClose"
    @close="handleClose"
  >
    <div v-loading="loading" class="skill-content-wrapper">
      <p v-if="loading" role="status">正文加载中…</p>
      <div v-if="error" role="alert">正文加载失败。<el-button @click="fetchContent">重试</el-button></div>
      <pre v-if="content" class="skill-content">{{ content }}</pre>
      <el-empty v-else-if="!loading && !error" description="暂无正文" />
    </div>
  </el-dialog>
</template>

<style scoped>
.skill-content-wrapper {
  min-height: 80px;
}
.skill-content {
  margin: 0;
  padding: 16px;
  background: var(--color-bg-subtle);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  font-family: var(--app-font-display);
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 60vh;
  overflow-y: auto;
}
</style>