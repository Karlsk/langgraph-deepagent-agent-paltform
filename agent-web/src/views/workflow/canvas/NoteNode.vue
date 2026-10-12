<script setup lang="ts">
import { computed } from 'vue'
import type { CanvasCommentDTO } from '@/workflow/v2Model'
import { NOTE_MIN_HEIGHT, NOTE_MIN_WIDTH } from '@/workflow/v2IoNodes'

export interface NoteNodeData {
  comment: CanvasCommentDTO
  onRemove?: (id: string) => void
  onChange?: (payload: { id: string; text: string }) => void
  onResize?: (payload: { id: string; width: number; height: number }) => void
}

const props = defineProps<{ data: NoteNodeData }>()

const style = computed(() => ({ width: `${props.data.comment.width}px`, height: `${props.data.comment.height}px` }))

function onResizeStart(event: PointerEvent): void {
  const onResize = props.data.onResize
  if (!onResize) return
  event.preventDefault()
  event.stopPropagation()
  const { id, width: startWidth, height: startHeight } = props.data.comment
  const startX = event.clientX
  const startY = event.clientY
  // 画布可缩放：用实际渲染宽度反推 flow 坐标比例，否则拖动距离与尺寸变化不一致。
  const rendered = (event.currentTarget as HTMLElement).closest('.canvas-note')?.getBoundingClientRect().width ?? 0
  const scale = rendered > 0 && startWidth > 0 ? rendered / startWidth : 1
  const onMove = (move: PointerEvent): void => onResize({
    id,
    width: Math.max(NOTE_MIN_WIDTH, Math.round(startWidth + (move.clientX - startX) / scale)),
    height: Math.max(NOTE_MIN_HEIGHT, Math.round(startHeight + (move.clientY - startY) / scale)),
  })
  const onUp = (): void => {
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', onUp)
  }
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
}
</script>

<template>
  <div
    class="canvas-note"
    :class="{ 'canvas-note--empty': !data.comment.text }"
    :data-testid="`canvas-note-${data.comment.id}`"
    :style="style"
  >
    <div class="canvas-note__bar">
      <span class="canvas-note__label">注释</span>
      <button type="button" class="canvas-note__remove" :data-testid="`note-delete-${data.comment.id}`" title="删除注释" @click.stop="data.onRemove?.(data.comment.id)">×</button>
    </div>
    <textarea
      class="canvas-note__text"
      :value="data.comment.text"
      placeholder="输入注释内容…"
      @pointerdown.stop
      @input="data.onChange?.({ id: data.comment.id, text: ($event.target as HTMLTextAreaElement).value })"
    />
    <div
      class="canvas-note__grip"
      :data-testid="`note-resize-${data.comment.id}`"
      title="拖动调整大小"
      @pointerdown="onResizeStart"
    />
  </div>
</template>

<style scoped>
.canvas-note {
  position: relative;
  display: flex;
  flex-direction: column;
  min-width: 120px;
  border: 1px solid var(--color-warning-600);
  border-radius: var(--radius-md);
  background: var(--color-bg-elevated);
  overflow: hidden;
}
.canvas-note--empty { border-style: dashed; }
.canvas-note__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 2px 6px;
  background: var(--color-bg-subtle);
  cursor: grab;
  font-size: 11px;
  color: var(--color-text-tertiary);
}
.canvas-note__remove { border: 0; background: none; color: var(--color-text-tertiary); cursor: pointer; font-size: 13px; line-height: 1; }
.canvas-note__remove:hover { color: var(--color-danger-600); }
.canvas-note__text {
  flex: 1;
  border: 0;
  background: none;
  padding: 6px;
  font-size: 12px;
  font-family: inherit;
  color: var(--color-text-primary);
  resize: none;
  outline: none;
}
.canvas-note__grip {
  position: absolute;
  right: 0;
  bottom: 0;
  width: 12px;
  height: 12px;
  cursor: nwse-resize;
  background: linear-gradient(135deg, transparent 50%, var(--color-border-default) 50%);
}
</style>
