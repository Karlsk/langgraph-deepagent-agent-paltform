<script setup lang="ts">
interface Props {
  open: boolean
  title?: string
}

withDefaults(defineProps<Props>(), {
  title: '工作流属性',
})

const emit = defineEmits<{ 'request-close': [] }>()

function onDialogInput(value: unknown): void {
  if (value !== true) emit('request-close')
}
</script>

<template>
  <el-dialog
    :model-value="open"
    :title="title"
    width="720px"
    :close-on-click-modal="false"
    data-testid="workflow-properties-dialog"
    @update:model-value="onDialogInput"
  >
    <div class="workflow-properties" data-workflow-draft>
      <slot />
    </div>
    <template #footer>
      <button type="button" class="app-btn app-btn--primary" data-testid="properties-close" @click="emit('request-close')">关闭</button>
    </template>
  </el-dialog>
</template>

<style scoped>
.workflow-properties { display: flex; flex-direction: column; gap: 12px; max-height: 64vh; overflow-y: auto; }
</style>
