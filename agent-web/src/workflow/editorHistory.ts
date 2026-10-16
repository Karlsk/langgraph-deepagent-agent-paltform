import { editableFingerprint, type EditableWorkflowContent } from './editorDocument'
import { cloneV2Value } from './v2Model'

export interface EditorHistoryState { past: EditableWorkflowContent[]; present: EditableWorkflowContent; future: EditableWorkflowContent[] }
const LIMIT = 100
export function createEditorHistory(content: EditableWorkflowContent): EditorHistoryState {
  return { past: [], present: cloneV2Value(content), future: [] }
}
export function commitEditorHistory(state: EditorHistoryState, next: EditableWorkflowContent): EditorHistoryState {
  if (editableFingerprint(state.present) === editableFingerprint(next)) return cloneV2Value(state)
  return cloneV2Value({ past: [...state.past, state.present].slice(-(LIMIT - 1)), present: next, future: [] })
}
export function undoEditorHistory(state: EditorHistoryState): EditorHistoryState {
  if (!state.past.length) return cloneV2Value(state)
  return cloneV2Value({ past: state.past.slice(0, -1), present: state.past.at(-1)!, future: [state.present, ...state.future] })
}
export function redoEditorHistory(state: EditorHistoryState): EditorHistoryState {
  if (!state.future.length) return cloneV2Value(state)
  return cloneV2Value({ past: [...state.past, state.present], present: state.future[0]!, future: state.future.slice(1) })
}
export function replaceEditorHistoryPresent(state: EditorHistoryState, next: EditableWorkflowContent): EditorHistoryState {
  return cloneV2Value({ past: state.past, present: next, future: [] })
}
