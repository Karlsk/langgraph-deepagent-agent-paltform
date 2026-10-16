import { describe, expect, it } from 'vitest'
import { richWorkflow } from '../fixtures/workflow-v2'
import { addWorkflowNode, moveWorkflowNodes, patchWorkflowNode } from '@/workflow/documentEdits'
import { assembleEditorDocument, editableFingerprint, getEditableContent } from '@/workflow/editorDocument'

describe('isolated workflow document operations', () => {
  it('adds with explicit position, preserves opaque metadata and rejects identity collisions', () => {
    const node = { ...structuredClone(richWorkflow.nodes[0]), key: 'new_node' }
    const next = addWorkflowNode(richWorkflow, node, { x: 40, y: 60 })
    expect(next.nodes.map(n => n.key)).toEqual(['fetch', 'loop_a', 'body_a', 'new_node'])
    expect(next.ui_layout.nodes?.new_node).toEqual({ x: 40, y: 60 })
    expect(next.edges).toEqual(richWorkflow.edges)
    node.config.extra = true
    expect(next.nodes.at(-1)?.config.extra).toBeUndefined()
    expect(() => addWorkflowNode(richWorkflow, richWorkflow.nodes[0], { x: 0, y: 0 })).toThrow()
    expect(() => addWorkflowNode(richWorkflow, { ...node, key: 'END' }, { x: 0, y: 0 })).toThrow()
  })
  it('patches stable identity, moves layout only, and leaves the original deeply isolated', () => {
    const next = patchWorkflowNode(richWorkflow, 'fetch', { name: 'Renamed' })
    const moved = moveWorkflowNodes(next, { fetch: { x: 42, y: 43 }, body_a: { x: 88, y: 99 } })
    expect(moved.nodes[0].name).toBe('Renamed')
    expect(moved.nodes[0].key).toBe('fetch')
    expect(moved.ui_layout.nodes?.body_a).toEqual({ x: 88, y: 99 })
    expect(moved.nodes[1].config.body).toEqual(['body_a'])
    expect(() => patchWorkflowNode(richWorkflow, 'fetch', { key: 'changed' })).toThrow()
    expect(() => moveWorkflowNodes(richWorkflow, { fetch: { x: Infinity, y: 0 } })).toThrow()
    moved.nodes[0].config.changed = true
    expect(richWorkflow.nodes[0].config.changed).toBeUndefined()
  })
  it('compares all editable fields with object-key invariance and ordered arrays, excluding metadata', () => {
    const content = getEditableContent(richWorkflow)
    const meta = { workflow_id: 'rich', kind: 'task' as const, version: 8, status: 'draft' as const }
    const assembled = assembleEditorDocument(meta, content)
    expect(assembled.version).toBe(8)
    expect(editableFingerprint(getEditableContent(assembled))).toBe(editableFingerprint(content))
    assembled.nodes[0].config = { b: false, a: null }
    content.nodes[0].config = { a: null, b: false }
    expect(editableFingerprint(getEditableContent(assembled))).toBe(editableFingerprint(content))
    content.edges.reverse()
    expect(editableFingerprint(getEditableContent(assembled))).not.toBe(editableFingerprint(content))
    expect(richWorkflow.nodes[0].config).toEqual({ plugin_setting: { enabled: true, count: 2 } })
  })
})
