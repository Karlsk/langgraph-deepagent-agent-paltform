// @vitest-environment happy-dom
/**
 * NoteNode 组件测试：尺寸样式、文本回调、删除回调、缩放手柄、textarea 阻断拖拽。
 * 回调经 provide/inject 注入（canvas 会对 props.nodes 做 JSON 深拷贝，函数无法随 data 传递）。
 */
import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, h, provide, type Component } from 'vue'

import NoteNode from '@/views/workflow/canvas/NoteNode.vue'
import { CANVAS_NOTE_ACTIONS, type CanvasNoteActions } from '@/views/workflow/canvas/noteActions'
import type { CanvasCommentDTO } from '@/workflow/v2Model'

function comment(overrides: Partial<CanvasCommentDTO> = {}): CanvasCommentDTO {
  return { id: 'n1', x: 0, y: 0, width: 220, height: 140, text: 'hello', ...overrides }
}

function mountNote(text = 'hello', actions: Partial<CanvasNoteActions> | null = null) {
  const Host = defineComponent({
    setup() {
      if (actions) provide(CANVAS_NOTE_ACTIONS, actions as CanvasNoteActions)
      return () => h(NoteNode, { data: { comment: comment({ text }) } })
    },
  })
  return mount(Host as Component).getComponent(NoteNode as Component)
}

describe('NoteNode 画布便签', () => {
  it('按 comment 尺寸渲染，展示文本', () => {
    const wrapper = mountNote()
    expect(wrapper.get('[data-testid="canvas-note-n1"]').attributes('style')).toContain('width: 220px')
    expect(wrapper.get('[data-testid="canvas-note-n1"]').attributes('style')).toContain('height: 140px')
    expect((wrapper.get('textarea').element as HTMLTextAreaElement).value).toBe('hello')
  })

  it('空文本时虚线边框', () => {
    const wrapper = mountNote('')
    expect(wrapper.get('[data-testid="canvas-note-n1"]').classes()).toContain('canvas-note--empty')
  })

  it('textarea input 调用注入的 onChange；删除按钮调用 onRemove', async () => {
    const onChange = vi.fn()
    const onRemove = vi.fn()
    const wrapper = mountNote('hello', { onChange, onRemove })
    await wrapper.get('textarea').setValue('changed')
    expect(onChange).toHaveBeenCalledWith({ id: 'n1', text: 'changed' })
    await wrapper.get('[data-testid="note-delete-n1"]').trigger('click')
    expect(onRemove).toHaveBeenCalledWith('n1')
  })

  it('未注入回调时交互不抛错', async () => {
    const wrapper = mountNote()
    await wrapper.get('textarea').setValue('changed')
    await wrapper.get('[data-testid="note-delete-n1"]').trigger('click')
    await wrapper.get('[data-testid="note-resize-n1"]').trigger('pointerdown', { clientX: 10, clientY: 10 })
    expect(wrapper.find('[data-testid="canvas-note-n1"]').exists()).toBe(true)
  })

  it('拖动手柄按增量调用 onResize，钳制最小尺寸，松开后停止', async () => {
    const onResize = vi.fn()
    const wrapper = mountNote('hello', { onResize })
    await wrapper.get('[data-testid="note-resize-n1"]').trigger('pointerdown', { clientX: 100, clientY: 100 })
    window.dispatchEvent(new PointerEvent('pointermove', { clientX: 140, clientY: 130 }))
    expect(onResize).toHaveBeenLastCalledWith({ id: 'n1', width: 260, height: 170 })
    window.dispatchEvent(new PointerEvent('pointermove', { clientX: 0, clientY: 0 }))
    expect(onResize).toHaveBeenLastCalledWith({ id: 'n1', width: 120, height: 64 })
    window.dispatchEvent(new PointerEvent('pointerup'))
    window.dispatchEvent(new PointerEvent('pointermove', { clientX: 300, clientY: 300 }))
    expect(onResize).toHaveBeenCalledTimes(2)
  })
})
