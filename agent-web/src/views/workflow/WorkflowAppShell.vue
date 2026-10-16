<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, type RouteLocationRaw } from 'vue-router'
import type { WorkflowAppIdentity, WorkflowAppSection } from '@/composables/useWorkflowAppIdentity'
const props = defineProps<{ identity: WorkflowAppIdentity; active: WorkflowAppSection; isNew: boolean; navigationOpen?: boolean }>()
const emit = defineEmits<{ 'update:navigationOpen': [open: boolean]; 'restore-navigation-focus': [] }>()
const route = useRoute()
const side = ref<HTMLElement>()
const root = ref<HTMLElement>()
const wide = ref(typeof matchMedia === 'function' ? matchMedia('(min-width: 1280px)').matches : true)
const modal = computed(() => !wide.value && !!props.navigationOpen)
const hidden = computed(() => !wide.value && !props.navigationOpen)
let media: MediaQueryList | undefined
let backgroundHeader: HTMLElement | null = null
let headerWasInert = false
let lastFocused: Element | null = null
function releaseHeader(): void {
  if (backgroundHeader) backgroundHeader.inert = headerWasInert
  backgroundHeader = null
}
function focusable(): HTMLElement[] {
  return Array.from(side.value?.querySelectorAll<HTMLElement>('a[href],button:not([disabled]),[tabindex="0"]') ?? [])
    .filter(element => getComputedStyle(element).display !== 'none')
}
function focusNavigation(): void {
  ;(side.value?.querySelector<HTMLElement>('[aria-current="page"]') ?? focusable()[0] ?? side.value)?.focus()
}
function close(): void {
  emit('update:navigationOpen', false)
  void nextTick(() => emit('restore-navigation-focus'))
}
function isForegroundDialog(target: EventTarget | null): boolean {
  const dialog = target instanceof Element ? target.closest('[aria-modal="true"]') : null
  return !!dialog && dialog !== side.value
}
function onKeydown(event: KeyboardEvent): void {
  if (!modal.value || isForegroundDialog(event.target)) return
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    close()
    return
  }
  if (event.key !== 'Tab') return
  const items = focusable()
  const first = items[0]
  const last = items.at(-1)
  if (!first || !last) { event.preventDefault(); side.value?.focus(); return }
  if (event.shiftKey && (document.activeElement === first || !side.value?.contains(document.activeElement))) {
    event.preventDefault(); last.focus()
  } else if (!event.shiftKey && (document.activeElement === last || !side.value?.contains(document.activeElement))) {
    event.preventDefault(); first.focus()
  }
}
function onFocus(event: FocusEvent): void {
  if (event.target instanceof Element && event.target !== document.body) lastFocused = event.target
  if (modal.value && !isForegroundDialog(event.target) && !side.value?.contains(event.target as Node)) focusNavigation()
}
function onMediaChange(event: MediaQueryListEvent): void {
  // CSS may hide and blur the sidebar before the media event is dispatched.
  const focused = document.activeElement === document.body ? lastFocused : document.activeElement
  const focusedInside = !!side.value?.contains(focused)
  const focusedTrigger = focused?.getAttribute('aria-controls') === 'workflow-application-navigation'
  wide.value = event.matches
  emit('update:navigationOpen', false)
  void nextTick(() => {
    if (!focusedInside && !(wide.value && focusedTrigger)) return
    if (wide.value) focusNavigation()
    else emit('restore-navigation-focus')
  })
}
watch(modal, async open => {
  releaseHeader()
  if (!open) return
  backgroundHeader = root.value?.parentElement?.querySelector<HTMLElement>('.app-header') ?? null
  if (backgroundHeader) { headerWasInert = backgroundHeader.inert; backgroundHeader.inert = true }
  await nextTick()
  if (modal.value) focusNavigation()
}, { flush: 'post' })
watch(() => route.fullPath, () => { if (modal.value) close() })
onMounted(() => {
  media = typeof matchMedia === 'function' ? matchMedia('(min-width: 1280px)') : undefined
  media?.addEventListener('change', onMediaChange)
  document.addEventListener('keydown', onKeydown, true)
  document.addEventListener('focusin', onFocus, true)
})
onBeforeUnmount(() => {
  media?.removeEventListener('change', onMediaChange)
  document.removeEventListener('keydown', onKeydown, true)
  document.removeEventListener('focusin', onFocus, true)
  releaseHeader()
})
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
  <div ref="root" class="workflow-app-shell" :data-testid="`workflow-shell-${identity.workflowId ?? 'new'}`">
    <button v-if="modal" type="button" class="workflow-navigation-mask" data-testid="workflow-navigation-mask" aria-label="关闭工作流导航" tabindex="-1" @click="close" />
    <aside id="workflow-application-navigation" ref="side" class="workflow-app-shell__side" :class="{ 'is-open': modal }" :inert="hidden || undefined" :aria-hidden="hidden || undefined" :role="modal ? 'dialog' : undefined" :aria-modal="modal || undefined" aria-label="工作流导航" tabindex="-1">
      <button v-if="!wide" class="workflow-navigation-close" type="button" data-testid="workflow-navigation-close" aria-label="关闭工作流导航" @click="close">关闭导航 ×</button>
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
    <main :inert="modal || undefined" class="workflow-app-shell__content" :class="{ 'is-designer': active === 'design' }"><slot /></main>
  </div>
</template>

<style scoped>
.workflow-app-shell { position: relative; overflow: hidden; display: flex; flex: 1; min-width: 0; min-height: 0; background: var(--color-bg-canvas); }
.workflow-app-shell__side { box-sizing: border-box; display: flex; flex-direction: column; gap: 14px; width: 200px; flex-shrink: 0; padding: 14px 12px; overflow-y: auto; border-right: 1px solid var(--color-border-default); background: var(--color-bg-surface); }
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
.workflow-navigation-mask { position: absolute; inset: 0; z-index: 30; border: 0; background: var(--color-overlay-mask); }
.workflow-navigation-close { padding: 6px; border: 1px solid var(--color-border-control); border-radius: var(--radius-md); color: var(--color-text-primary); background: var(--color-bg-surface); cursor: pointer; }
@media (max-width: 1279px) {
  .workflow-app-shell__side { position: absolute; inset: 0 auto 0 0; z-index: 31; visibility: hidden; }
  .workflow-app-shell__side.is-open { visibility: visible; box-shadow: var(--shadow-lg); }
}
</style>
