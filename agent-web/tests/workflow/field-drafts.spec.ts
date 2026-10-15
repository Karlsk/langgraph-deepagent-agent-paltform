import { describe, expect, it } from 'vitest'
import { createWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import { draftOwnerId } from '@/workflow/fieldDrafts'

describe('page-owned field drafts', () => {
  it('keeps independent invalid fields and nodes, and repairs only the owning field', () => {
    const drafts = createWorkflowFieldDrafts()
    const a = { nodeKey: 'a', fieldPath: ['inputs', 'amount'] }
    const b = { nodeKey: 'a', fieldPath: ['inputs', 'body'] }
    const c = { nodeKey: 'b', fieldPath: ['inputs', 'amount'] }
    drafts.write(a, { raw: '-', mode: 'number', error: '请输入数字' })
    drafts.write(b, { raw: '{', mode: 'json', error: '请输入 JSON' })
    drafts.write(c, { raw: '1e', mode: 'number', error: '请输入数字' })
    drafts.clear(a)
    expect(drafts.blockingReasons.value.map(item => item.owner)).toEqual([b, c])
    expect(drafts.read(b)?.raw).toBe('{')
    drafts.discardNode('a')
    expect(drafts.read(b)).toBeNull()
    expect(drafts.read(c)?.raw).toBe('1e')
    expect(drafts.blockingReasons.value).toHaveLength(1)
  })
  it('uses segment identities and scoped discard without confusing prefixes or separators', () => {
    const drafts = createWorkflowFieldDrafts()
    const a = { nodeKey: 'a', fieldPath: ['inputs', 'a/b'] }
    const b = { nodeKey: 'a', fieldPath: ['inputs', 'a', 'b'] }
    expect(draftOwnerId(a)).not.toBe(draftOwnerId(b))
    drafts.write(a, { raw: '{', mode: 'json', error: 'invalid' })
    drafts.write(b, { raw: '-', mode: 'number', error: 'invalid' })
    drafts.discardField({ nodeKey: 'a', fieldPath: ['inputs', 'a'] })
    expect(drafts.read(a)?.raw).toBe('{')
    expect(drafts.read(b)).toBeNull()
  })
  it('retains valid formatting without treating it as a save blocker', () => {
    const drafts = createWorkflowFieldDrafts()
    const owner = { nodeKey: 'a', fieldPath: ['inputs', 'body'] }
    const value = { raw: '{\n "a": 1\n}', mode: 'json' as const, error: null }
    drafts.write(owner, value)
    value.raw = 'caller mutation'
    expect(drafts.read(owner)?.raw).toBe('{\n "a": 1\n}')
    expect(drafts.blockingReasons.value).toEqual([])
  })
})
