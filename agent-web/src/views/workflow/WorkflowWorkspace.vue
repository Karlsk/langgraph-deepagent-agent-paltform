<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { workspaceLayout } from '@/workflow/workspaceLayout'
import { hasVisibleWorkflowDialog } from '@/workflow/editorFocus'

const props = withDefaults(defineProps<{ rightOpen: boolean; bottomOpen: boolean; bottomAvailable: boolean; rightTitle?: string; bottomTitle?: string }>(), { rightTitle: '图结构与问题', bottomTitle: '运行实例' })
const emit = defineEmits<{ 'update:rightOpen': [open: boolean]; 'update:bottomOpen': [open: boolean] }>()
const stage = ref<HTMLElement>()
const right = ref<HTMLElement>()
const bottom = ref<HTMLElement>()
const rightTrigger = ref<HTMLButtonElement>()
const bottomTrigger = ref<HTMLButtonElement>()
const width = ref(0)
const height = ref(0)
const viewportWidth = ref(window.innerWidth)
const rightWidth = ref(380)
const bottomHeight = ref(240)
const layout = computed(() => workspaceLayout({ width: width.value, height: height.value, viewportWidth: viewportWidth.value, rightOpen: props.rightOpen, bottomOpen: props.bottomOpen && props.bottomAvailable, rightWidth: rightWidth.value, bottomHeight: bottomHeight.value }))
const exclusivePanels = computed(() => layout.value.rightOverlay || layout.value.bottomOverlay)
defineExpose({ exclusivePanels })
let disposed = false
let observer: ResizeObserver | undefined
let lastOpened: 'right' | 'bottom' = 'right'
let rightFocus: HTMLElement | null = null
let bottomFocus: HTMLElement | null = null
let stopResize: (() => void) | undefined
function restoreFocus(panel: HTMLElement | undefined, previous: HTMLElement | null, trigger: HTMLButtonElement | undefined): void {
  if (disposed) return
  const active = document.activeElement
  if (active && active !== document.body && !panel?.contains(active)) return
  let available = !!previous?.isConnected && !panel?.contains(previous)
  for (let element = previous; available && element; element = element.parentElement) {
    const style = getComputedStyle(element)
    if (element.inert || element.getAttribute('aria-hidden') === 'true' || style.display === 'none' || style.visibility === 'hidden') available = false
    if (element instanceof HTMLDetailsElement && !element.open && !element.querySelector('summary')?.contains(previous)) available = false
  }
  if (available) previous?.focus()
  else trigger?.focus()
}
watch(() => [props.rightOpen, props.bottomOpen], (value, old) => {
  if (value[1] && !old[1]) lastOpened = 'bottom'
  else if (value[0] && !old[0]) lastOpened = 'right'
}, { flush: 'sync' })
watch([layout, () => props.rightOpen, () => props.bottomOpen], () => {
  if (props.rightOpen && props.bottomOpen && props.bottomAvailable && (layout.value.rightOverlay || layout.value.bottomOverlay)) {
    if (lastOpened === 'bottom') emit('update:rightOpen', false)
    else emit('update:bottomOpen', false)
  }
})
watch(() => [props.rightOpen, layout.value.rightOverlay], async ([open, overlay], previous) => {
  if (open && overlay && (!previous?.[0] || !previous?.[1])) {
    rightFocus = !hasVisibleWorkflowDialog() && document.activeElement instanceof HTMLElement && document.activeElement !== document.body ? document.activeElement : null
    await nextTick()
    if (!disposed && props.rightOpen && layout.value.rightOverlay && !hasVisibleWorkflowDialog() && !right.value?.contains(document.activeElement)) right.value?.querySelector<HTMLButtonElement>('button[data-close]')?.focus()
  } else if (!open && previous?.[0]) {
    await nextTick()
    restoreFocus(right.value, rightFocus, rightTrigger.value)
    rightFocus = null
  }
}, { immediate: true })
watch(() => [props.bottomOpen, layout.value.bottomOverlay], async ([open, overlay], previous) => {
  if (open && overlay && (!previous?.[0] || !previous?.[1])) {
    bottomFocus = !hasVisibleWorkflowDialog() && document.activeElement instanceof HTMLElement && document.activeElement !== document.body ? document.activeElement : null
    await nextTick()
    if (!disposed && props.bottomOpen && layout.value.bottomOverlay && !hasVisibleWorkflowDialog() && !bottom.value?.contains(document.activeElement)) bottom.value?.querySelector<HTMLButtonElement>('button[data-close]')?.focus()
  } else if (!open && previous?.[0]) {
    await nextTick()
    restoreFocus(bottom.value, bottomFocus, bottomTrigger.value)
    bottomFocus = null
  }
}, { immediate: true })
function escape(event: KeyboardEvent): void {
  if (event.defaultPrevented || event.isComposing || event.key !== 'Escape') return
  const target = event.target
  if (!(target instanceof Element) || target.closest('[role="dialog"], [role="menu"], .el-popper')) return
  if (props.rightOpen && right.value?.contains(target)) {
    event.preventDefault(); emit('update:rightOpen', false)
  } else if (props.bottomOpen && layout.value.bottomOverlay && bottom.value?.contains(target)) {
    event.preventDefault(); emit('update:bottomOpen', false)
  }
}
function resizeStart(kind: 'right' | 'bottom', event: PointerEvent): void {
  if (event.button !== 0) return
  stopResize?.()
  event.preventDefault()
  const start = kind === 'right' ? event.clientX : event.clientY
  const original = kind === 'right' ? layout.value.rightWidth : layout.value.bottomHeight
  function move(value: PointerEvent): void {
    const requested = original + start - (kind === 'right' ? value.clientX : value.clientY)
    if (kind === 'right') rightWidth.value = workspaceLayout({ width: width.value, height: height.value, viewportWidth: viewportWidth.value, rightOpen: true, bottomOpen: false, rightWidth: requested, bottomHeight: bottomHeight.value }).rightWidth
    else bottomHeight.value = Math.max(160, Math.min(height.value - 240, requested))
  }
  stopResize = () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', finish); window.removeEventListener('pointercancel', finish); stopResize = undefined }
  function finish(): void { stopResize?.() }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', finish)
  window.addEventListener('pointercancel', finish)
}
function resizeKey(kind: 'right' | 'bottom', event: KeyboardEvent): void {
  const increase = kind === 'right' ? 'ArrowLeft' : 'ArrowUp'
  const decrease = kind === 'right' ? 'ArrowRight' : 'ArrowDown'
  if (event.key !== increase && event.key !== decrease) return
  event.preventDefault()
  const delta = event.key === increase ? 16 : -16
  if (kind === 'right') rightWidth.value = Math.max(320, Math.min(Math.min(480, width.value - (viewportWidth.value >= 1440 ? 760 : 600)), layout.value.rightWidth + delta))
  else bottomHeight.value = Math.max(160, Math.min(height.value - 240, layout.value.bottomHeight + delta))
}
function onWindowResize(): void { viewportWidth.value = window.innerWidth }
onMounted(() => {
  const bounds = stage.value?.getBoundingClientRect()
  width.value = bounds?.width ?? 0; height.value = bounds?.height ?? 0
  observer = new ResizeObserver(entries => {
    const bounds = entries.find(entry => entry.target === stage.value)?.contentRect
    if (bounds) { width.value = bounds.width; height.value = bounds.height }
  })
  if (stage.value) observer.observe(stage.value)
  window.addEventListener('resize', onWindowResize)
  document.addEventListener('keydown', escape)
})
onBeforeUnmount(() => { disposed = true; observer?.disconnect(); stopResize?.(); window.removeEventListener('resize', onWindowResize); document.removeEventListener('keydown', escape) })
</script>

<template>
  <section class="workflow-workspace" aria-label="工作流工作台">
    <div ref="stage" data-testid="workspace-stage" class="workspace-stage" :style="{ gridTemplateColumns: `minmax(0, 1fr) ${rightOpen && !layout.rightOverlay ? layout.rightWidth : 0}px` }">
      <div class="workspace-center">
        <div class="workspace-canvas"><slot name="canvas" /></div>
        <section ref="bottom" v-show="bottomOpen && bottomAvailable" data-testid="workspace-bottom" class="workspace-bottom" :class="{ 'is-overlay': layout.bottomOverlay }" :style="{ height: `${layout.bottomHeight}px` }" :aria-hidden="!bottomOpen || !bottomAvailable || undefined" :inert="!bottomOpen || !bottomAvailable || undefined" :aria-label="bottomTitle">
          <div v-if="!layout.bottomOverlay" class="workspace-resizer workspace-resizer--bottom" role="separator" tabindex="0" :aria-label="`调整${bottomTitle}高度`" aria-orientation="horizontal" :aria-valuenow="layout.bottomHeight" @pointerdown="resizeStart('bottom', $event)" @keydown="resizeKey('bottom', $event)" />
          <header><strong>{{ bottomTitle }}</strong><button data-close class="app-btn app-btn--secondary" :aria-label="`收起${bottomTitle}`" @click="emit('update:bottomOpen', false)">×</button></header>
          <div class="workspace-panel-body"><slot name="bottom" /></div>
        </section>
      </div>
      <aside ref="right" v-show="rightOpen" data-testid="workspace-right" class="workspace-right" :class="{ 'is-overlay': layout.rightOverlay }" :style="{ width: `${layout.rightWidth}px` }" :aria-hidden="!rightOpen || undefined" :inert="!rightOpen || undefined" :aria-label="rightTitle">
        <div v-if="!layout.rightOverlay" data-testid="workspace-right-resizer" class="workspace-resizer workspace-resizer--right" role="separator" tabindex="0" aria-label="调整结构面板宽度" aria-orientation="vertical" :aria-valuenow="layout.rightWidth" aria-valuemin="320" :aria-valuemax="Math.min(480, width - (viewportWidth >= 1440 ? 760 : 600))" @pointerdown="resizeStart('right', $event)" @keydown="resizeKey('right', $event)" />
        <header><strong :title="rightTitle"><slot name="right-title">{{ rightTitle }}</slot></strong><button data-close class="app-btn app-btn--secondary" :aria-label="rightTitle === '图结构与问题' ? '收起图结构' : `收起${rightTitle}`" @click="emit('update:rightOpen', false)">×</button></header>
        <div class="workspace-panel-body"><slot name="right" /></div>
      </aside>
    </div>
    <footer class="workspace-switches">
      <button ref="rightTrigger" class="app-btn app-btn--secondary" :aria-expanded="rightOpen" @click="emit('update:rightOpen', !rightOpen)">{{ rightTitle }}</button>
      <button v-if="bottomAvailable" ref="bottomTrigger" data-testid="workspace-bottom-toggle" class="app-btn app-btn--secondary" :aria-expanded="bottomOpen" @click="emit('update:bottomOpen', !bottomOpen)">{{ bottomTitle }}</button>
    </footer>
  </section>
</template>

<style scoped>
.workflow-workspace { display: flex; flex-direction: column; flex: 1; min-width: 0; min-height: 0; overflow: hidden; }
.workspace-stage { position: relative; display: grid; flex: 1; min-width: 0; min-height: 0; overflow: hidden; }
.workspace-center { position: relative; display: flex; flex-direction: column; min-width: 0; min-height: 0; }
.workspace-canvas { display: flex; flex: 1; min-width: 0; min-height: 0; overflow: hidden; }
.workspace-right, .workspace-bottom { box-sizing: border-box; position: relative; display: flex; flex-direction: column; min-width: 0; min-height: 0; background: var(--color-bg-surface); }
.workspace-right { border-left: 1px solid var(--color-border-default); padding-left: 5px; }
.workspace-bottom { flex-shrink: 0; border-top: 1px solid var(--color-border-default); padding-top: 5px; }
.workspace-right.is-overlay { position: absolute; top: 0; bottom: 0; right: 0; z-index: 20; max-width: 100%; box-shadow: var(--shadow-lg); }
.workspace-bottom.is-overlay { position: absolute; inset: auto 0 0; z-index: 20; max-height: 100%; box-shadow: var(--shadow-lg); }
header { display: flex; align-items: center; justify-content: space-between; flex-shrink: 0; padding: 6px 10px; font-size: 13px; border-bottom: 1px solid var(--color-border-default); }
.workspace-panel-body { flex: 1; min-height: 0; min-width: 0; overflow: auto; padding: 10px; }
.workspace-switches { display: flex; gap: 8px; padding: 4px 8px; border-top: 1px solid var(--color-border-default); }
.workspace-switches .app-btn { padding: 2px 8px; min-height: 24px; font-size: 12px; }
.workspace-resizer { position: absolute; z-index: 1; touch-action: none; }
.workspace-resizer:focus-visible { outline: 2px solid var(--color-focus-ring); outline-offset: -2px; }
.workspace-resizer--right { left: 0; top: 0; bottom: 0; width: 5px; cursor: ew-resize; }
.workspace-resizer--bottom { left: 0; right: 0; top: 0; height: 5px; cursor: ns-resize; }
</style>

<style scoped>
.workspace-right header > strong { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.workspace-right header > button { flex-shrink: 0; }
.workspace-switches button { min-width: 0; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
