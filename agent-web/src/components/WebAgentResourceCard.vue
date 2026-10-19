<script lang="ts">
export interface ResourceCardAction {
  key: string
  label: string
  disabled?: boolean
  loading?: boolean
  danger?: boolean
  hint?: string
}
</script>

<script setup lang="ts">
import { ref } from 'vue'

const props = withDefaults(defineProps<{
  title: string
  identityLabel: string
  description?: string
  primaryLabel: string
  primaryDisabled?: boolean
  primaryHint?: string
  statusText?: string
  statusType?: 'success' | 'warning' | 'info' | 'danger'
  actions?: ResourceCardAction[]
}>(), { actions: () => [] })
const emit = defineEmits<{ open: []; action: [key: string] }>()
const menuTrigger = ref<HTMLButtonElement>()
const dropdown = ref<{ handleClose: () => void }>()
function open(): void { if (!props.primaryDisabled) emit('open') }
function closeMenu(): void {
  dropdown.value?.handleClose()
  menuTrigger.value?.focus({ preventScroll: true })
}
function restoreMenuFocus(visible: boolean): void {
  const trigger = menuTrigger.value
  if (!visible && trigger && document.activeElement?.closest('[role="menu"]')?.getAttribute('aria-labelledby') === trigger.id) trigger.focus({ preventScroll: true })
}
function pick(command: unknown): void {
  const action = props.actions.find(item => item.key === command)
  if (!action || action.disabled || action.loading) return
  // Modal focus traps must remember the persistent trigger, not a disappearing menu item.
  menuTrigger.value?.focus({ preventScroll: true })
  emit('action', action.key)
}
</script>

<template>
  <article class="web-agent-resource-card">
    <header class="web-agent-resource-card__head">
      <span class="web-agent-resource-card__icon" aria-hidden="true"><slot name="icon">{{ title.charAt(0).toUpperCase() || 'R' }}</slot></span>
      <div class="web-agent-resource-card__heading">
        <span class="web-agent-resource-card__identity">{{ identityLabel }}</span>
        <h2 class="web-agent-resource-card__heading-title">
          <button type="button" class="web-agent-resource-card__open" :disabled="primaryDisabled" :title="primaryHint || title" :aria-label="`${primaryLabel}：${title}`" @click="open">{{ title }}</button>
        </h2>
      </div>
      <el-dropdown v-if="actions.length" ref="dropdown" class="web-agent-resource-card__menu" trigger="click" @command="pick" @visible-change="restoreMenuFocus">
        <button ref="menuTrigger" type="button" class="web-agent-resource-card__menu-trigger" :aria-label="`更多操作：${title}`">⋯</button>
        <template #dropdown>
          <el-dropdown-menu @keydown.esc.capture.prevent.stop="closeMenu">
            <el-dropdown-item v-for="action in actions" :key="action.key" :command="action.key" :disabled="action.disabled || action.loading" :title="action.hint">
              <span :class="{ 'web-agent-resource-card__danger': action.danger }" :aria-busy="action.loading || undefined">{{ action.label }}<template v-if="action.loading">…</template></span>
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </header>
    <div v-if="statusText" class="web-agent-resource-card__status" :class="statusType && `web-agent-resource-card__status--${statusType}`">{{ statusText }}</div>
    <p class="web-agent-resource-card__description">{{ description?.trim() || '暂无描述' }}</p>
    <div class="web-agent-resource-card__metadata"><slot name="metadata" /></div>
    <p v-if="primaryDisabled && primaryHint" class="web-agent-resource-card__hint">{{ primaryHint }}</p>
  </article>
</template>

<style scoped>
.web-agent-resource-card { position: relative; display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border: 1px solid var(--color-border-default); border-radius: var(--radius-lg); background: var(--color-bg-surface); box-shadow: var(--shadow-sm); transition: box-shadow var(--duration-base) var(--ease-standard); }
.web-agent-resource-card:hover { box-shadow: var(--shadow-md); }
.web-agent-resource-card__head { display: flex; align-items: flex-start; gap: 10px; }
.web-agent-resource-card__icon { display: grid; place-items: center; flex: 0 0 36px; height: 36px; border-radius: var(--radius-md); color: var(--color-primary-600); background: var(--color-primary-50); font-size: 16px; font-weight: 600; }
.web-agent-resource-card__heading { flex: 1; min-width: 0; }
.web-agent-resource-card__identity { color: var(--color-text-tertiary); font-size: 12px; }
.web-agent-resource-card__heading-title { margin: 2px 0 0; font-size: 14px; }
.web-agent-resource-card__open { display: block; width: 100%; padding: 0; overflow: hidden; border: 0; background: none; color: var(--color-text-primary); font: inherit; font-weight: 600; text-align: left; text-overflow: ellipsis; white-space: nowrap; cursor: pointer; }
.web-agent-resource-card__open::after { position: absolute; inset: 0; border-radius: var(--radius-lg); content: ''; }
.web-agent-resource-card__open:focus-visible { outline: none; }
.web-agent-resource-card__open:focus-visible::after { outline: 2px solid var(--color-focus-ring); outline-offset: 2px; }
.web-agent-resource-card__open:disabled { cursor: not-allowed; color: var(--color-text-secondary); }
.web-agent-resource-card__menu { position: relative; z-index: 1; }
.web-agent-resource-card__menu-trigger { border: 1px solid var(--color-border-control); border-radius: var(--radius-sm); padding: 2px 8px; background: var(--color-bg-surface); color: var(--color-text-secondary); font-size: 18px; cursor: pointer; }
.web-agent-resource-card__menu-trigger:focus-visible { outline: 2px solid var(--color-focus-ring); outline-offset: 2px; }
.web-agent-resource-card__danger { color: var(--color-danger-600); }
.web-agent-resource-card__status { align-self: flex-start; color: var(--color-text-secondary); font-size: 12px; }
.web-agent-resource-card__status--success { color: var(--color-success-600); }
.web-agent-resource-card__status--warning { color: var(--color-warning-600); }
.web-agent-resource-card__status--danger { color: var(--color-danger-600); }
.web-agent-resource-card__description { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; overflow-wrap: anywhere; min-height: 39px; margin: 0; color: var(--color-text-secondary); font-size: 13px; line-height: 1.5; }
.web-agent-resource-card__metadata { display: flex; flex-wrap: wrap; gap: 6px 12px; min-width: 0; margin-top: auto; padding-top: 10px; border-top: 1px solid var(--color-border-default); color: var(--color-text-secondary); font-size: 12px; overflow-wrap: anywhere; }
.web-agent-resource-card__hint { margin: 0; color: var(--color-warning-600); font-size: 12px; overflow-wrap: anywhere; }
</style>
