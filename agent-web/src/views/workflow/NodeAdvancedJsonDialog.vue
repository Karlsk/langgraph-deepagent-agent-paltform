<script setup lang="ts">
const props = withDefaults(defineProps<{ open: boolean; text: string; readonly: boolean; invalid: boolean; title?: string }>(), { title: '高级节点 JSON' })
const emit = defineEmits<{ 'request-close': []; 'restore-focus': []; input: [event: Event]; 'draft-input': [event: Event]; 'draft-change': [event: Event] }>()
</script>
<template>
  <el-dialog :model-value="props.open" :title="title" width="min(960px, calc(100vw - 32px))" top="24px" :close-on-click-modal="false" data-testid="node-advanced-json-dialog" class="node-advanced-json-dialog" @update:model-value="(value: boolean) => { if (!value) emit('request-close') }" @closed="emit('restore-focus')">
    <div class="advanced-json-body" data-workflow-draft @input.capture="emit('draft-input', $event)" @change.capture="emit('draft-change', $event)">
      <p>编辑当前节点的高级字段。关闭保留原文，无效草稿仍阻止保存。</p>
      <p v-if="invalid" role="alert">节点 JSON 解析或结构校验失败，请修正原文。</p>
      <slot />
      <textarea data-testid="node-json" :value="text" :readonly="readonly" spellcheck="false" aria-label="高级节点 JSON" @input="emit('input', $event)" />
    </div>
    <template #footer><button type="button" data-testid="node-advanced-json-close" class="app-btn app-btn--primary" @click="emit('request-close')">关闭</button></template>
  </el-dialog>
</template>
<style scoped>
.advanced-json-body { display: flex; flex-direction: column; gap: 8px; min-height: 0; }
p { margin: 0; font-size: 12px; color: var(--color-text-secondary); }
p[role="alert"] { color: var(--color-danger-600); }
textarea { box-sizing: border-box; width: 100%; min-height: min(50dvh, 440px); resize: vertical; font-family: monospace; font-size: 12px; }
:global(.node-advanced-json-dialog) { display: flex; flex-direction: column; max-height: calc(100dvh - 48px); margin-bottom: 24px; }
:global(.node-advanced-json-dialog > .el-dialog__body) { overflow: auto; min-height: 0; }
:global(.node-advanced-json-dialog > .el-dialog__footer) { flex-shrink: 0; }
</style>
