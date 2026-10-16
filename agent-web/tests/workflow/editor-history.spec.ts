import { expect, it } from 'vitest'
import { getEditableContent } from '@/workflow/editorDocument'
import { createEditorHistory, commitEditorHistory, undoEditorHistory, redoEditorHistory, replaceEditorHistoryPresent } from '@/workflow/editorHistory'
import { richWorkflow } from '../fixtures/workflow-v2'

it('isolates every nested snapshot, bounds total snapshots and discards redo after canonical save', () => {
  const original = getEditableContent(richWorkflow)
  let state = createEditorHistory(original)
  for (let i = 1; i <= 101; i++) state = commitEditorHistory(state, { ...original, description: String(i) })
  expect(state.past.length + state.future.length + 1).toBe(100)
  const savedState = state
  state = undoEditorHistory(state)
  state.present.nodes[0].config.mutable = ['changed']
  expect(savedState.past.at(-1)?.nodes[0].config.mutable).toBeUndefined()
  expect(savedState.present.nodes[0].config.mutable).toBeUndefined()
  state = redoEditorHistory(state)
  expect(state.present.description).toBe('101')
  const normalized = replaceEditorHistoryPresent(undoEditorHistory(state), { ...original, description: 'canonical' })
  expect(normalized.future).toEqual([])
  expect(normalized.present.description).toBe('canonical')
  expect(normalized.past.length).toBe(98)
  expect(original.nodes[0].config.mutable).toBeUndefined()
})
it('empty undo/redo and identical content remain isolated no-ops', () => {
  const initial = createEditorHistory(getEditableContent(richWorkflow))
  const undo = undoEditorHistory(initial); const redo = redoEditorHistory(initial)
  const committed = commitEditorHistory(initial, getEditableContent(richWorkflow))
  expect(undo).toEqual(initial); expect(redo).toEqual(initial); expect(committed.past).toEqual([])
  undo.present.nodes[0].config.changed = true
  expect(initial.present.nodes[0].config.changed).toBeUndefined()
  expect(redo.present.nodes[0].config.changed).toBeUndefined()
})
