// @vitest-environment happy-dom
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import MessageRowsEditor from '@/views/workflow/panel/MessageRowsEditor.vue'
import { createBlankWorkflow } from '@/workflow/v2Model'
import { WORKFLOW_FIELD_DRAFTS } from '@/workflow/fieldDrafts'
import { createWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import { bindingField } from '../helpers/bindingEditor'

const owner = { nodeKey: 'llm', fieldPath: ['inputs', 'messages'] }
describe('explicit ordered messages', () => {
  it('edits roles/content, moves and removes rows while preserving unrelated row keys', async () => {
    let w: ReturnType<typeof mount>
    const rows = [{ role: 'system', content: 'rules', extra: { keep: true } }, { role: 'user', content: 'question' }]
    w = mount(MessageRowsEditor, { props: { modelValue: rows, owner, 'onUpdate:modelValue': (value: unknown) => w.setProps({ modelValue: value }) } })
    await w.get('[data-testid="message-role-1"]').setValue('assistant')
    await w.get('[data-testid="message-content-1"]').setValue('quoted "answer"\nline')
    await w.get('[data-testid="message-up-1"]').trigger('click')
    expect(w.emitted('update:modelValue')?.at(-1)?.[0]).toEqual([{ role: 'assistant', content: 'quoted "answer"\nline' }, rows[0]])
    await w.get('[data-testid="message-remove-0"]').trigger('click')
    expect(w.emitted('update:modelValue')?.at(-1)?.[0]).toEqual([rows[0]])
    await w.get('[data-testid="message-add"]').trigger('click')
    expect(w.emitted('update:modelValue')?.at(-1)?.[0]).toEqual([rows[0], { role: 'user', content: '' }])
  })
  it('keeps invalid row text and blocks moving/deleting until that field is repaired or discarded', async () => {
    const drafts = createWorkflowFieldDrafts()
    const props = { modelValue: [{ role: 'user', content: 1 }, { role: 'assistant', content: 'answer' }], owner }
    const global = { provide: { [WORKFLOW_FIELD_DRAFTS as symbol]: drafts } }
    const first = mount(MessageRowsEditor, { props, global })
    await first.get('[data-testid="message-content-0"]').setValue('-')
    expect(first.get('[data-testid="message-down-0"]').attributes('disabled')).toBeDefined()
    first.unmount()
    const reopened = mount(MessageRowsEditor, { props, global })
    expect((reopened.get('[data-testid="message-content-0"]').element as HTMLInputElement).value).toBe('-')
    await bindingField(reopened, 'message-content-0').get('[data-testid="discard-message-content-0"]').trigger('click')
    expect(reopened.get('[data-testid="message-down-0"]').attributes('disabled')).toBeUndefined()
  })
  it('binds chat history only through explicit action, explains priority and clears by omission', async () => {
    const definition = createBlankWorkflow('chat', 'chat')
    const w = mount(MessageRowsEditor, { props: { modelValue: undefined, owner, definition } })
    expect(w.emitted('update:modelValue')).toBeUndefined()
    await w.get('[data-testid="messages-use-history"]').trigger('click')
    expect(w.emitted('update:modelValue')?.at(-1)?.[0]).toEqual({ ref: ['sys', 'history'] })
    expect(w.text()).toContain('不自动追加')
    await w.get('[data-testid="messages-clear"]').trigger('click')
    expect(w.emitted('clear')).toHaveLength(1)
    expect(w.emitted('update:modelValue')).toHaveLength(1)
  })
  it('preserves unsupported advanced rows, emits no coercion on mode switches, and obeys readonly', async () => {
    const value = [{ unknown: [1, false] }]
    const w = mount(MessageRowsEditor, { props: { modelValue: value, owner } })
    expect(w.text()).toContain('高级')
    await w.get('[data-testid="messages-mode"]').setValue('rows')
    expect(w.emitted('update:modelValue')).toBeUndefined()
    await w.setProps({ readonly: true })
    await w.get('[data-testid="message-add"]').trigger('click')
    expect(w.emitted('update:modelValue')).toBeUndefined()
  })
})
