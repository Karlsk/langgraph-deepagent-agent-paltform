<script setup lang="ts">
interface Props {
  open: boolean
  title?: string
  closeBlocked?: boolean
  closeHint?: string
}

const props = withDefaults(defineProps<Props>(), {
  title: '节点配置',
  closeBlocked: false,
  closeHint: '请先修正无效的节点草稿再关闭。',
})

const emit = defineEmits<{ 'request-close': [] }>()

function onDialogInput(value: unknown): void {
  if (value !== true && !props.closeBlocked) emit('request-close')
}
function requestClose(): void {
  if (!props.closeBlocked) emit('request-close')
}
</script>

<template>
  <el-dialog
    :model-value="open"
    :title="title"
    width="760px"
    :close-on-click-modal="false"
    :show-close="!closeBlocked"
    data-testid="node-config-dialog"
    @update:model-value="onDialogInput"
  >
    <div class="node-config-dialog__body" data-workflow-draft>
      <slot />
    </div>
    <template #footer>
      <p v-if="closeBlocked" class="node-config-dialog__hint" role="alert">{{ closeHint }}</p>
      <button type="button" class="app-btn app-btn--primary" data-testid="node-config-close" :disabled="closeBlocked" @click="requestClose">关闭</button>
    </template>
  </el-dialog>
</template>

<style scoped>
.node-config-dialog__body { display: flex; flex-direction: column; }
.node-config-dialog__hint { margin: 0 0 8px; font-size: 12px; color: var(--color-danger-600); }
</style>
