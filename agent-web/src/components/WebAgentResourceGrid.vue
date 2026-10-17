<script setup lang="ts">
defineProps<{ loading: boolean; error?: unknown; hasData: boolean; filtered: boolean; emptyMessage: string }>()
const emit = defineEmits<{ retry: [] }>()
</script>

<template>
  <section class="web-agent-resource-grid" aria-label="资源列表" :aria-busy="loading">
    <p v-if="loading" class="web-agent-resource-grid__status" role="status">加载中…<span v-if="hasData"> 以下为上次成功结果。</span></p>
    <div v-if="error" class="web-agent-resource-grid__error" role="alert">
      <span>列表加载失败，请重试。<template v-if="hasData"> 以下为上次成功结果。</template></span>
      <button type="button" class="app-btn app-btn--secondary" :disabled="loading" @click="emit('retry')">重试</button>
    </div>
    <p v-if="!loading && !error && !hasData" class="web-agent-resource-grid__empty">{{ filtered ? '没有匹配的结果，请调整筛选条件。' : emptyMessage }}</p>
    <div class="web-agent-resource-grid__items">
      <div v-if="$slots.create" class="web-agent-resource-grid__create"><slot name="create" /></div>
      <slot v-if="hasData" />
    </div>
  </section>
</template>

<style scoped>
.web-agent-resource-grid { min-width: 0; }
.web-agent-resource-grid__items { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 280px), 1fr)); gap: 16px; }
.web-agent-resource-grid__create { display: flex; min-height: 180px; border: 1px dashed var(--color-border-control); border-radius: var(--radius-lg); background: var(--color-bg-surface); }
.web-agent-resource-grid__create :deep(button), .web-agent-resource-grid__create :deep(a) { display: flex; align-items: center; justify-content: center; width: 100%; border: 0; border-radius: inherit; padding: 16px; background: transparent; color: var(--color-primary-600); font: inherit; text-decoration: none; cursor: pointer; }
.web-agent-resource-grid__create :deep(button:focus-visible), .web-agent-resource-grid__create :deep(a:focus-visible) { outline: 2px solid var(--color-focus-ring); outline-offset: 2px; }
.web-agent-resource-grid__status, .web-agent-resource-grid__empty { color: var(--color-text-secondary); font-size: 13px; }
.web-agent-resource-grid__error { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 12px; color: var(--color-danger-600); font-size: 13px; }
</style>
