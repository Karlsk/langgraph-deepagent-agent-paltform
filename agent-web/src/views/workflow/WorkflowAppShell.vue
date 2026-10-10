<script setup lang="ts">
/**
 * 工作流应用页壳（仿 Dify 左侧导航）：日志 / 监测 / 访问 API 三页共用。
 *
 * 只读元信息自取自足（listWorkflows 里按 id 命中），不与设计器共享状态：
 * 设计器持有可编辑草稿，页壳只需要名称与 kind 这类展示字段。
 */
import { computed, onMounted, ref, watch } from 'vue'
import { listWorkflows, type WorkflowSummary } from '@/api/workflow'

type WorkflowAppSection = 'design' | 'api' | 'logs' | 'monitoring'

const props = defineProps<{ workflowId: string; active: WorkflowAppSection }>()

const NAV: { key: WorkflowAppSection; label: string; path: string }[] = [
  { key: 'design', label: '编排', path: 'design' },
  { key: 'api', label: '访问 API', path: 'api' },
  { key: 'logs', label: '日志', path: 'logs' },
  { key: 'monitoring', label: '监测', path: 'monitoring' },
]

const summary = ref<WorkflowSummary | null>(null)
const title = computed(() => summary.value?.name?.trim() || props.workflowId)
const kindLabel = computed(() => ((summary.value?.kind ?? 'task') === 'chat' ? '对话型' : '任务型'))
const monogram = computed(() => title.value.trim().charAt(0).toUpperCase() || 'W')
const statusLabel = computed(() => ((summary.value?.status ?? 'draft') === 'published' ? '已发布' : '草稿'))

async function loadSummary(): Promise<void> {
  try {
    const rows = await listWorkflows()
    summary.value = rows.find((row) => row.workflow_id === props.workflowId) ?? null
  } catch {
    // 元信息缺失只影响标题展示；页面主数据由各自视图负责。
    summary.value = null
  }
}

onMounted(loadSummary)
watch(() => props.workflowId, loadSummary)
</script>

<template>
  <div class="workflow-app-shell" :data-testid="`workflow-shell-${workflowId}`">
    <aside class="workflow-app-shell__side">
      <router-link class="workflow-app-shell__back" data-testid="shell-back" :to="{ name: 'workflow' }">
        ← 工作流管理
      </router-link>
      <header class="workflow-app-shell__app">
        <span class="workflow-app-shell__monogram" aria-hidden="true">{{ monogram }}</span>
        <div class="workflow-app-shell__heading">
          <strong class="workflow-app-shell__title" data-testid="shell-title">{{ title }}</strong>
          <span class="workflow-app-shell__sub">{{ kindLabel }} · {{ statusLabel }} · v{{ summary?.version ?? 1 }}</span>
        </div>
      </header>
      <nav class="workflow-app-shell__nav" aria-label="工作流应用导航">
        <router-link
          v-for="item in NAV"
          :key="item.key"
          class="workflow-app-shell__link"
          :class="{ 'is-active': active === item.key }"
          :data-testid="`shell-nav-${item.key}`"
          :aria-current="active === item.key ? 'page' : undefined"
          :to="`/workflow/${workflowId}/${item.path}`"
        >
          {{ item.label }}
        </router-link>
      </nav>
    </aside>
    <main class="workflow-app-shell__content">
      <slot :summary="summary" />
    </main>
  </div>
</template>

<style scoped>
.workflow-app-shell { display: flex; min-height: 0; height: 100%; background: var(--color-bg-canvas); }
.workflow-app-shell__side {
  display: flex;
  flex-direction: column;
  gap: 14px;
  width: 216px;
  flex-shrink: 0;
  padding: 14px 12px;
  border-right: 1px solid var(--color-border-default);
  background: var(--color-bg-surface);
}
.workflow-app-shell__back {
  color: var(--color-text-tertiary);
  font-size: 12px;
  text-decoration: none;
}
.workflow-app-shell__back:hover { color: var(--color-primary-600); }
.workflow-app-shell__app { display: flex; gap: 10px; align-items: center; }
.workflow-app-shell__monogram {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  flex-shrink: 0;
  border-radius: var(--radius-md);
  background: var(--color-primary-50);
  color: var(--color-primary-600);
  font-family: var(--app-font-display);
  font-size: 15px;
  font-weight: 600;
}
.workflow-app-shell__heading { min-width: 0; }
.workflow-app-shell__title {
  display: block;
  overflow: hidden;
  color: var(--color-text-primary);
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.workflow-app-shell__sub { color: var(--color-text-tertiary); font-size: 12px; }
.workflow-app-shell__nav { display: flex; flex-direction: column; gap: 4px; }
.workflow-app-shell__link {
  padding: 7px 10px;
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  font-size: 13px;
  text-decoration: none;
}
.workflow-app-shell__link:hover { background: var(--color-bg-subtle); color: var(--color-text-primary); }
.workflow-app-shell__link.is-active {
  background: var(--color-primary-50);
  color: var(--color-primary-600);
  font-weight: 600;
}
.workflow-app-shell__content { flex: 1; min-width: 0; overflow-y: auto; padding: 16px; }
</style>
