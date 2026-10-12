import type { InjectionKey } from 'vue'

export interface CanvasNoteActions {
  onRemove: (id: string) => void
  onChange: (payload: { id: string; text: string }) => void
  onResize: (payload: { id: string; width: number; height: number }) => void
}

// 便签回调走 provide/inject：WorkflowCanvas 用 JSON 深拷贝克隆 props.nodes，
// 挂在 data 上的函数会被剥掉，真实浏览器里便签将完全无响应。
export const CANVAS_NOTE_ACTIONS: InjectionKey<CanvasNoteActions> = Symbol('canvas-note-actions')
