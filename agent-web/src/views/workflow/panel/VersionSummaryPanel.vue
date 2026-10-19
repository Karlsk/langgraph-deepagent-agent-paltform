<script setup lang="ts">
import { useWorkflowVersions } from '@/composables/useWorkflowVersions'
const props = defineProps<{ workflowId: string; savedVersion: number | null; dirty: boolean; active: boolean }>()
const state = useWorkflowVersions({ workflowId: () => props.workflowId, active: () => props.active, savedVersion: () => props.savedVersion })
const { items, page, total, loading, error, requestedPage, hasLoaded } = state
const { load, retry, refresh } = state
defineExpose({ refresh, hasLoaded })
</script>
<template>
<section data-testid="version-summary-panel" aria-label="只读版本摘要" class="version-summary-panel">
 <p>已保存版本 v{{ savedVersion ?? '—' }}<span v-if="dirty"> · 草稿尚未保存（或有待处理修改）</span></p>
 <p>仅提供版本摘要；没有历史正文预览或恢复能力。编辑器继续编辑当前定义。</p>
 <p v-if="loading" role="status">正在读取第 {{ requestedPage }} 页…</p>
 <p v-if="error" role="alert">{{ error }}</p>
 <button v-if="error" data-testid="versions-retry" class="app-btn app-btn--secondary" :disabled="loading" @click="retry">重试第 {{ requestedPage }} 页</button>
 <ul><li v-for="item in items" :key="item.version">v{{ item.version }} · {{ item.kind }} · {{ item.status }} · {{ item.created_at }}<p>{{ item.comment ?? '—' }}</p></li></ul>
 <p v-if="hasLoaded && !items.length && !loading && !error">暂无版本摘要。</p>
 <nav aria-label="版本分页"><button data-testid="versions-prev" class="app-btn app-btn--secondary" :disabled="page <= 1 || loading" @click="load(page - 1)">上一页</button><span>第 {{ page }} 页 · {{ total }} 个版本</span><button data-testid="versions-next" class="app-btn app-btn--secondary" :disabled="page * 20 >= total || loading" @click="load(page + 1)">下一页</button></nav>
</section>
</template>
<style scoped>
.version-summary-panel { font-size:12px;overflow-wrap:anywhere;min-width:0; } p { white-space:pre-wrap;margin:8px 0; } ul { padding-left:18px; } li { border-bottom:1px solid var(--color-border-default);padding:6px 0; } nav { display:flex;gap:8px;flex-wrap:wrap;align-items:center; }
</style>
