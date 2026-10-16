<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'

export interface ContextMenuItem {
  id: string
  label: string
  disabled?: boolean
  hint?: string
  danger?: boolean
}

interface Props {
  visible: boolean
  x: number
  y: number
  items: ContextMenuItem[]
}

const props = defineProps<Props>()
const emit = defineEmits<{ action: [id: string]; close: [] }>()
const menu = ref<HTMLElement | null>(null)
const position = ref({ x: props.x, y: props.y })
function fitViewport(): void {
  if (!props.visible || !menu.value) return
  const bounds = menu.value.getBoundingClientRect()
  position.value = { x: Math.max(8, Math.min(props.x, window.innerWidth - bounds.width - 8)), y: Math.max(8, Math.min(props.y, window.innerHeight - bounds.height - 8)) }
}
watch([() => props.visible, () => props.x, () => props.y, () => props.items], async () => {
  await nextTick()
  fitViewport()
}, { immediate: true, deep: true, flush: 'post' })

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && props.visible) emit('close')
}
function onPointerdown(event: PointerEvent): void {
  if (!props.visible) return
  const target = event.target
  if (target instanceof Element && target.closest('[data-testid="canvas-context-menu"]')) return
  emit('close')
}
watch(() => props.visible, (visible) => {
  if (!visible) return
  window.addEventListener('resize', fitViewport)
  document.addEventListener('keydown', onKeydown)
  document.addEventListener('pointerdown', onPointerdown, true)
}, { immediate: true, flush: 'post' })
onBeforeUnmount(() => {
  window.removeEventListener('resize', fitViewport)
  document.removeEventListener('keydown', onKeydown)
  document.removeEventListener('pointerdown', onPointerdown, true)
})
watch(() => props.visible, (visible) => {
  if (visible) return
  window.removeEventListener('resize', fitViewport)
  document.removeEventListener('keydown', onKeydown)
  document.removeEventListener('pointerdown', onPointerdown, true)
})
</script>

<template>
  <div
    v-if="visible"
    ref="menu"
    class="canvas-context-menu"
    data-testid="canvas-context-menu"
    role="menu"
    :style="{ left: `${position.x}px`, top: `${position.y}px` }"
  >
    <button
      v-for="item in items"
      :key="item.id"
      type="button"
      role="menuitem"
      class="canvas-context-menu__item"
      :class="{ 'canvas-context-menu__item--danger': item.danger }"
      :data-testid="`ctx-item-${item.id}`"
      :disabled="item.disabled"
      :title="item.hint"
      @click="emit('action', item.id)"
    >
      {{ item.label }}<span v-if="item.disabled && item.hint" class="canvas-context-menu__hint">{{ item.hint }}</span>
    </button>
  </div>
</template>

<style scoped>
.canvas-context-menu {
  position: fixed;
  z-index: 30;
  box-sizing: border-box;
  min-width: min(168px, calc(100vw - 16px));
  max-width: calc(100vw - 16px);
  max-height: calc(100vh - 16px);
  overflow: auto;
  padding: 4px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  background: var(--color-bg-elevated);
  box-shadow: 0 8px 24px rgb(0 0 0 / 12%);
}
.canvas-context-menu__item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  padding: 6px 10px;
  border: 0;
  border-radius: var(--radius-sm);
  background: none;
  color: var(--color-text-primary);
  font-size: 13px;
  text-align: left;
  cursor: pointer;
}
.canvas-context-menu__item:hover:not(:disabled) { background: var(--color-bg-subtle); }
.canvas-context-menu__item--danger { color: var(--color-danger-600); }
.canvas-context-menu__item:disabled { color: var(--color-text-tertiary); cursor: not-allowed; }
.canvas-context-menu__hint { font-size: 11px; color: var(--color-text-tertiary); }
</style>
