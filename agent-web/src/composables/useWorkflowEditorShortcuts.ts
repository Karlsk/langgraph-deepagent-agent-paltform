import { onBeforeUnmount, onMounted, type Ref } from 'vue'
import { hasVisibleWorkflowDialog } from '@/workflow/editorFocus'

interface HistoryShortcuts {
  composing: Ref<boolean>
  blocked(): boolean
  canUndo(): boolean
  canRedo(): boolean
  undo(): unknown
  redo(): unknown
}
export function useWorkflowEditorShortcuts(options: HistoryShortcuts): void {
  const composing = options.composing
  function onCompositionStart(): void { composing.value = true }
  function onCompositionEnd(): void { composing.value = false }
  function onKey(event: KeyboardEvent): void {
    if (event.defaultPrevented || event.isComposing || composing.value || event.altKey || options.blocked() || hasVisibleWorkflowDialog()) return
    const element = event.target
    if (element instanceof Element && element.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="textbox"], [role="dialog"], .monaco-editor, .cm-editor')) return
    const mac = /mac|iphone|ipad/i.test(navigator.platform)
    if (!(mac ? event.metaKey && !event.ctrlKey : event.ctrlKey && !event.metaKey)) return
    const key = event.key.toLowerCase()
    const action = key === 'z' ? event.shiftKey ? 'redo' : 'undo' : !mac && key === 'y' && !event.shiftKey ? 'redo' : null
    if (!action || !(action === 'undo' ? options.canUndo() : options.canRedo())) return
    event.preventDefault()
    options[action]()
  }
  onMounted(() => { document.addEventListener('keydown', onKey); document.addEventListener('compositionstart', onCompositionStart); document.addEventListener('compositionend', onCompositionEnd) })
  onBeforeUnmount(() => { document.removeEventListener('keydown', onKey); document.removeEventListener('compositionstart', onCompositionStart); document.removeEventListener('compositionend', onCompositionEnd) })
}
