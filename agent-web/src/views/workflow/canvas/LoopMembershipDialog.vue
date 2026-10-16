<script setup lang="ts">
const props = defineProps<{ preview: { label: string; before: string[]; after: string[]; error: string | null } | null; readonly?: boolean }>()
const emit = defineEmits<{ confirm: []; cancel: [] }>()
</script>
<template>
  <el-dialog :model-value="preview !== null" title="调整 Loop 成员预览" :close-on-click-modal="false" @update:model-value="$event !== true && emit('cancel')">
    <section v-if="preview" data-testid="loop-membership-preview">
      <strong>{{ preview.label }}</strong>
      <p>当前成员：{{ preview.before.join('、') || '无' }}</p><p>确认后成员：{{ preview.after.join('、') || '无' }}</p>
      <p>同时应用本次位置变化；执行连线保持现有声明。不完整拓扑可作为草稿继续修复，请随后预检。</p>
      <p v-if="preview.error" role="alert">{{ preview.error }}</p>
    </section>
    <template #footer><button class="app-btn app-btn--secondary" data-testid="loop-membership-cancel" @click="emit('cancel')">取消</button><button class="app-btn app-btn--primary" data-testid="loop-membership-confirm" :disabled="readonly || !preview || !!preview.error" @click="!readonly && !props.preview?.error && emit('confirm')">确认调整</button></template>
  </el-dialog>
</template>
