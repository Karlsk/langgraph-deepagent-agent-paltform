<script setup lang="ts">
/**
 * 工作流应用卡片：仿 Dify 应用卡，卡片主体进编排，页脚直达日志/监测，
 * 溢出菜单承载访问 API / 试运行 / 删除。
 */
import { computed, ref } from 'vue'
import type { WorkflowSummary } from '@/api/workflow'

const props = defineProps<{ summary: WorkflowSummary }>()
const emit = defineEmits<{
  design: []
  logs: []
  monitoring: []
  api: []
  execute: []
  remove: []
}>()

const menuOpen = ref(false)
const title = computed(() => props.summary.name?.trim() || props.summary.workflow_id)
const kind = computed(() => props.summary.kind ?? 'task')
const kindLabel = computed(() => (kind.value === 'chat' ? '对话' : '任务'))
const monogram = computed(() => title.value.trim().charAt(0).toUpperCase() || 'W')
const status = computed(() => props.summary.status ?? 'draft')
const statusLabel = computed(() => (status.value === 'published' ? '已发布' : '草稿'))

function pick(event: 'api' | 'execute' | 'remove'): void {
  menuOpen.value = false
  if (event === 'api') emit('api')
  else if (event === 'execute') emit('execute')
  else emit('remove')
}
</script>

<template>
  <article
    class="workflow-app-card"
    :data-testid="`workflow-card-${summary.workflow_id}`"
    :data-kind="kind"
  >
    <header class="workflow-app-card__head">
      <span class="workflow-app-card__monogram" aria-hidden="true">{{ monogram }}</span>
      <div class="workflow-app-card__heading">
        <button
          type="button"
          class="workflow-app-card__title"
          :data-testid="`card-design-${summary.workflow_id}`"
          @click="emit('design')"
        >
          {{ title }}
        </button>
        <code class="workflow-app-card__id">{{ summary.workflow_id }}</code>
      </div>
      <div class="workflow-app-card__menu">
        <button
          type="button"
          class="workflow-app-card__menu-btn"
          data-testid="card-menu"
          aria-haspopup="menu"
          :aria-expanded="menuOpen"
          @click="menuOpen = !menuOpen"
        >
          ⋯
        </button>
        <ul v-if="menuOpen" class="workflow-app-card__menu-list" role="menu" data-testid="card-menu-list">
          <li><button type="button" role="menuitem" data-testid="card-action-api" @click="pick('api')">访问 API</button></li>
          <li><button type="button" role="menuitem" data-testid="card-action-execute" @click="pick('execute')">试运行</button></li>
          <li>
            <button type="button" role="menuitem" class="is-danger" data-testid="card-action-delete" @click="pick('remove')">
              删除
            </button>
          </li>
        </ul>
      </div>
    </header>

    <p class="workflow-app-card__desc" :data-testid="`card-desc-${summary.workflow_id}`">
      {{ summary.description?.trim() || '暂无描述' }}
    </p>

    <dl class="workflow-app-card__meta">
      <div><dt>类型</dt><dd>{{ kindLabel }}</dd></div>
      <div><dt>状态</dt><dd :data-status="status">{{ statusLabel }} · v{{ summary.version ?? 1 }}</dd></div>
      <div><dt>节点</dt><dd>{{ summary.node_count }}</dd></div>
      <div><dt>入口</dt><dd>{{ summary.entry_point || '—' }}</dd></div>
    </dl>

    <footer class="workflow-app-card__foot">
      <button type="button" class="workflow-app-card__action" :data-testid="`card-logs-${summary.workflow_id}`" @click="emit('logs')">
        日志
      </button>
      <button type="button" class="workflow-app-card__action" :data-testid="`card-monitoring-${summary.workflow_id}`" @click="emit('monitoring')">
        监测
      </button>
      <button type="button" class="workflow-app-card__action is-primary" :data-testid="`card-open-${summary.workflow_id}`" @click="emit('design')">
        编排
      </button>
    </footer>
  </article>
</template>

<style scoped>
.workflow-app-card {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-lg);
  background: var(--color-bg-surface);
  box-shadow: var(--shadow-sm);
  transition: box-shadow var(--duration-base) var(--ease-standard);
}
.workflow-app-card:hover { box-shadow: var(--shadow-md); }
.workflow-app-card__head { display: flex; align-items: flex-start; gap: 10px; }
.workflow-app-card__monogram {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: var(--radius-md);
  background: var(--color-primary-50);
  color: var(--color-primary-600);
  font-family: var(--app-font-display);
  font-size: 16px;
  font-weight: 600;
}
.workflow-app-card[data-kind='chat'] .workflow-app-card__monogram {
  background: color-mix(in srgb, var(--color-accent-500) 14%, var(--color-bg-surface));
  color: var(--color-success-600);
}
.workflow-app-card__heading { flex: 1; min-width: 0; }
.workflow-app-card__title {
  display: block;
  max-width: 100%;
  overflow: hidden;
  padding: 0;
  border: 0;
  background: none;
  color: var(--color-text-primary);
  font-size: 14px;
  font-weight: 600;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}
.workflow-app-card__title:hover { color: var(--color-primary-600); }
.workflow-app-card__id {
  display: block;
  overflow: hidden;
  color: var(--color-text-tertiary);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.workflow-app-card__menu { position: relative; }
.workflow-app-card__menu-btn {
  padding: 2px 8px;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: none;
  color: var(--color-text-secondary);
  cursor: pointer;
}
.workflow-app-card__menu-btn:hover { border-color: var(--color-border-default); background: var(--color-bg-subtle); }
.workflow-app-card__menu-list {
  position: absolute;
  top: 28px;
  right: 0;
  z-index: 2;
  min-width: 132px;
  margin: 0;
  padding: 4px;
  list-style: none;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  box-shadow: var(--shadow-md);
}
.workflow-app-card__menu-list button {
  width: 100%;
  padding: 6px 8px;
  border: 0;
  border-radius: var(--radius-sm);
  background: none;
  color: var(--color-text-primary);
  font-size: 12px;
  text-align: left;
  cursor: pointer;
}
.workflow-app-card__menu-list button:hover { background: var(--color-bg-subtle); }
.workflow-app-card__menu-list button.is-danger { color: var(--color-danger-600); }
.workflow-app-card__desc {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
  min-height: 34px;
  margin: 0;
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.5;
}
.workflow-app-card__meta {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px 12px;
  margin: 0;
  padding: 10px 0;
  border-top: 1px solid var(--color-border-default);
  border-bottom: 1px solid var(--color-border-default);
}
.workflow-app-card__meta div { display: flex; gap: 6px; min-width: 0; font-size: 12px; }
.workflow-app-card__meta dt { color: var(--color-text-tertiary); }
.workflow-app-card__meta dd {
  overflow: hidden;
  margin: 0;
  color: var(--color-text-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.workflow-app-card__meta dd[data-status='published'] { color: var(--color-success-600); }
.workflow-app-card__foot { display: flex; gap: 8px; justify-content: flex-end; }
.workflow-app-card__action {
  padding: 4px 10px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
}
.workflow-app-card__action:hover { border-color: var(--color-border-strong); color: var(--color-text-primary); }
.workflow-app-card__action.is-primary {
  border-color: var(--color-primary-500);
  background: var(--color-primary-500);
  color: var(--color-text-on-solid);
}
</style>
