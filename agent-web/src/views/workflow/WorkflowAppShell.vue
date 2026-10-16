<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, type RouteLocationRaw } from 'vue-router'
import type { WorkflowAppIdentity, WorkflowAppSection } from '@/composables/useWorkflowAppIdentity'
const props = defineProps<{ identity: WorkflowAppIdentity; active: WorkflowAppSection; isNew: boolean }>()
const route = useRoute()
const navigation: { key: WorkflowAppSection; label: string }[] = [{ key: 'design', label: '编排' }, { key: 'api', label: '访问 API' }, { key: 'logs', label: '日志' }, { key: 'monitoring', label: '监测' }]
const title = computed(() => props.identity.name?.trim() || (props.isNew ? '新建工作流' : props.identity.workflowId) || '工作流')
const kindLabel = computed(() => props.identity.kind === 'task' ? '任务型' : props.identity.kind === 'chat' ? '对话型' : '类型未知')
const statusLabel = computed(() => props.isNew ? '尚未创建' : props.identity.status === 'draft' ? '草稿' : props.identity.status === 'published' ? '已发布' : '状态未知')
function destination(section: WorkflowAppSection): RouteLocationRaw {
  if (section === props.active) return route.fullPath
  return { name: 'workflow-' + section, params: { workflowId: props.identity.workflowId } }
}
</script>

<template>
  <div class="workflow-app-shell" :data-testid="`workflow-shell-${identity.workflowId ?? 'new'}`">
    <aside class="workflow-app-shell__side">
      <router-link class="workflow-app-shell__back" data-testid="shell-back" :to="{ name: 'workflow' }">← 工作流管理</router-link>
      <header class="workflow-app-shell__app">
        <span class="workflow-app-shell__monogram" aria-hidden="true">{{ title.charAt(0).toUpperCase() }}</span>
        <div class="workflow-app-shell__heading">
          <strong class="workflow-app-shell__title" data-testid="shell-title" :title="title">{{ title }}</strong>
          <span class="workflow-app-shell__sub">{{ kindLabel }} · {{ statusLabel }}<template v-if="!isNew"> · {{ identity.version == null ? '版本未知' : `v${identity.version}` }}</template></span>
        </div>
      </header>
      <nav class="workflow-app-shell__nav" aria-label="工作流应用导航">
        <template v-for="item in navigation" :key="item.key">
          <span v-if="isNew && item.key !== 'design'" class="workflow-app-shell__link is-disabled" role="link" aria-disabled="true" :data-testid="`shell-nav-${item.key}`" title="请先创建工作流">{{ item.label }}</span>
          <router-link v-else class="workflow-app-shell__link" :class="{ 'is-active': active === item.key }" :data-testid="`shell-nav-${item.key}`" :aria-current="active === item.key ? 'page' : undefined" :to="destination(item.key)">{{ item.label }}</router-link>
        </template>
      </nav>
      <p v-if="isNew" class="workflow-app-shell__hint">请先创建工作流，再访问 API、日志和监测。</p>
    </aside>
    <main class="workflow-app-shell__content" :class="{ 'is-designer': active === 'design' }"><slot /></main>
  </div>
</template>

<style scoped>
.workflow-app-shell { display: flex; flex: 1; min-width: 0; min-height: 0; background: var(--color-bg-canvas); }
.workflow-app-shell__side { box-sizing: border-box; display: flex; flex-direction: column; gap: 14px; width: 200px; flex-shrink: 0; padding: 14px 12px; border-right: 1px solid var(--color-border-default); background: var(--color-bg-surface); }
.workflow-app-shell__back { color: var(--color-text-tertiary); font-size: 12px; text-decoration: none; }
.workflow-app-shell__back:hover { color: var(--color-primary-600); }
.workflow-app-shell__app { display: flex; gap: 10px; align-items: center; }
.workflow-app-shell__monogram { display: grid; place-items: center; width: 34px; height: 34px; flex-shrink: 0; border-radius: var(--radius-md); background: var(--color-primary-50); color: var(--color-primary-600); font-family: var(--app-font-display); font-size: 15px; font-weight: 600; }
.workflow-app-shell__heading { min-width: 0; }
.workflow-app-shell__title { display: block; overflow: hidden; color: var(--color-text-primary); font-size: 13px; text-overflow: ellipsis; white-space: nowrap; }
.workflow-app-shell__sub, .workflow-app-shell__hint { color: var(--color-text-tertiary); font-size: 12px; }
.workflow-app-shell__nav { display: flex; flex-direction: column; gap: 4px; }
.workflow-app-shell__link { padding: 7px 10px; border-radius: var(--radius-md); color: var(--color-text-secondary); font-size: 13px; text-decoration: none; }
.workflow-app-shell__link:hover { background: var(--color-bg-subtle); color: var(--color-text-primary); }
.workflow-app-shell__link.is-active { background: var(--color-primary-50); color: var(--color-primary-600); font-weight: 600; }
.workflow-app-shell__link.is-disabled { color: var(--color-text-tertiary); cursor: not-allowed; }
.workflow-app-shell__content { flex: 1; min-width: 0; min-height: 0; overflow-y: auto; padding: 16px; }
.workflow-app-shell__content.is-designer { display: flex; padding: 0; overflow: hidden; }
</style>
