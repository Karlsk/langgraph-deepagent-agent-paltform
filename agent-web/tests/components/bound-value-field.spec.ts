// @vitest-environment happy-dom
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import NodeValueFieldsV2 from '@/views/workflow/panel/NodeValueFieldsV2.vue'
import BoundValueField from '@/views/workflow/panel/BoundValueField.vue'
import { createWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import { WORKFLOW_FIELD_DRAFTS, type DraftOwner } from '@/workflow/fieldDrafts'

const owner: DraftOwner = { nodeKey: 'writer', fieldPath: ['inputs', 'value'] }
function emitted(wrapper: ReturnType<typeof mount>) { return wrapper.emitted('update:modelValue')?.at(-1)?.[0] }

describe('typed binding value', () => {
  it('uses numeric/boolean/enum controls and preserves zero, false and omission', async () => {
    const number = mount(BoundValueField, { props: { modelValue: undefined, type: 'int', title: 'Count', owner, testId: 'value' } })
    expect(number.find('textarea').exists()).toBe(false)
    expect(number.text()).toContain('未设置')
    await number.get('[data-testid="value"]').setValue('0')
    expect(emitted(number)).toBe(0)
    const flag = mount(BoundValueField, { props: { modelValue: true, type: 'bool', title: 'Flag', owner, testId: 'flag' } })
    await flag.get('[data-testid="flag"]').setValue(false)
    expect(emitted(flag)).toBe(false)
    const method = mount(BoundValueField, { props: { modelValue: 'GET', type: 'str', enumValues: ['GET', 'POST'], title: 'Method', owner, testId: 'method' } })
    expect(method.get('[data-testid="method"]').element.tagName).toBe('SELECT')
    await method.get('[data-testid="method"]').setValue('POST')
    expect(emitted(method)).toBe('POST')
    await number.get('[data-testid="clear-value"]').trigger('click')
    expect(number.emitted('clear')).toHaveLength(1)
    expect(number.emitted('update:modelValue')).toEqual([[0]])
  })
  it('keeps invalid raw text across unmount/reopen and never clears another owner', async () => {
    const drafts = createWorkflowFieldDrafts()
    const options = { props: { modelValue: 1, type: 'int' as const, title: 'Value', owner, testId: 'number' }, global: { provide: { [WORKFLOW_FIELD_DRAFTS as symbol]: drafts } } }
    const first = mount(BoundValueField, options)
    // type=text + inputmode allows incomplete numbers to remain visible, rather than browser sanitizing them.
    await first.get('[data-testid="number"]').setValue('-')
    expect(emitted(first)).toBeUndefined()
    expect(drafts.blockingReasons.value).toHaveLength(1)
    first.unmount()
    expect(drafts.read(owner)?.raw).toBe('-')
    const second = mount(BoundValueField, options)
    expect((second.get('[data-testid="number"]').element as HTMLInputElement).value).toBe('-')
    drafts.write({ nodeKey: 'other', fieldPath: ['inputs', 'body'] }, { raw: '{', mode: 'json', error: 'JSON' })
    await second.get('[data-testid="number"]').setValue('0')
    expect(emitted(second)).toBe(0)
    expect(drafts.blockingReasons.value.map(item => item.owner.nodeKey)).toEqual(['other'])
  })
  it('shows unsupported advanced values without converting them when modes change', async () => {
    const value = { nested: [false, 0, 'quoted "value"\nline'] }
    const wrapper = mount(BoundValueField, { props: { modelValue: value, type: 'str', title: 'Advanced', owner, testId: 'value' } })
    expect(wrapper.text()).toContain('高级')
    await wrapper.get('[data-testid="binding-mode"]').setValue('template')
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
    expect(value.nested).toEqual([false, 0, 'quoted "value"\nline'])
  })
  it('edits actual object/array child values instead of constructing JSON strings', async () => {
    const wrapper = mount(BoundValueField, { props: { modelValue: { count: 1, flag: true }, type: 'object', title: 'Body', owner, testId: 'body' } })
    await wrapper.get('[data-testid="body-count"]').setValue('0')
    expect(emitted(wrapper)).toEqual({ count: 0, flag: true })
    const array = mount(BoundValueField, { props: { modelValue: [true, 3], type: 'list', title: 'Rows', owner, testId: 'rows' } })
    await array.get('[data-testid="rows-0"]').setValue(false)
    expect(emitted(array)).toEqual([false, 3])
  })
  it('blocks array movement while a row is invalid and explicitly discards just that field', async () => {
    const drafts = createWorkflowFieldDrafts()
    const wrapper = mount(BoundValueField, { props: { modelValue: [1, 2], type: 'list', title: 'Rows', owner, testId: 'rows' }, global: { provide: { [WORKFLOW_FIELD_DRAFTS as symbol]: drafts } } })
    await wrapper.get('[data-testid="rows-0"]').setValue('-')
    const down = wrapper.findAll('button').find(button => button.text() === '下移')!
    expect(down.attributes('disabled')).toBeDefined()
    await down.trigger('click')
    expect(emitted(wrapper)).toBeUndefined()
    drafts.write({ nodeKey: 'other', fieldPath: ['config', 'x'] }, { raw: '{', mode: 'json', error: 'JSON' })
    await wrapper.get('[data-testid="discard-rows-0"]').trigger('click')
    expect((wrapper.get('[data-testid="rows-0"]').element as HTMLInputElement).value).toBe('1')
    expect(drafts.blockingReasons.value.map(item => item.owner.nodeKey)).toEqual(['other'])
    expect(down.attributes('disabled')).toBeUndefined()
  })

  it('keeps object values containing a ref key and sibling keys as objects', async () => {
    const value = { ref: ['input', 'x'], enabled: false }
    const wrapper = mount(BoundValueField, { props: { modelValue: value, type: 'object', title: 'Body', owner, testId: 'body' } })
    expect((wrapper.get('[data-testid="binding-mode"]').element as HTMLSelectElement).value).toBe('fixed')
    await wrapper.get('[data-testid="body-enabled"]').setValue(true)
    expect(emitted(wrapper)).toEqual({ ref: ['input', 'x'], enabled: true })
  })

  it('preserves the old value while selecting another literal type and restores the pending editor on reopen', async () => {
    const drafts = createWorkflowFieldDrafts()
    const options = { props: { modelValue: { count: 1 }, title: 'Value', owner, testId: 'value' }, global: { provide: { [WORKFLOW_FIELD_DRAFTS as symbol]: drafts } } }
    const first = mount(BoundValueField, options)
    await first.get('[data-testid="fixed-type"]').setValue('str')
    expect(emitted(first)).toBeUndefined()
    expect(drafts.blockingReasons.value).toHaveLength(1)
    first.unmount()
    const second = mount(BoundValueField, options)
    expect((second.get('[data-testid="value"]').element as HTMLTextAreaElement).value).toBe('')
    await second.get('[data-testid="value"]').setValue('literal')
    expect(emitted(second)).toBe('literal')
    expect(drafts.blockingReasons.value).toHaveLength(0)
  })

  it('requires explicit discard before changing a mode that owns invalid text', async () => {
    const wrapper = mount(BoundValueField, { props: { modelValue: 2, type: 'int', title: 'Value', owner, testId: 'value' } })
    await wrapper.get('[data-testid="binding-mode"]').setValue('json')
    await wrapper.get('[data-testid="value"]').setValue('{ unfinished')
    expect(wrapper.get('[data-testid="binding-mode"]').attributes('disabled')).toBeDefined()
    await wrapper.get('[data-testid="binding-mode"]').setValue('fixed')
    expect((wrapper.get('[data-testid="value"]').element as HTMLTextAreaElement).value).toBe('{ unfinished')
    expect(emitted(wrapper)).toBeUndefined()
  })

  it('shows a pre-existing ref in a static field as an advanced value without offering a picker', () => {
    const value = { ref: ['input', 'temperature'] }
    const w = mount(BoundValueField, { props: { modelValue: value, type: 'float', title: 'Static', owner, testId: 'static', supportsRef: false, supportsTemplate: false } })
    expect((w.get('[data-testid="binding-mode"]').element as HTMLSelectElement).value).toBe('json')
    expect(JSON.parse((w.get('[data-testid="static"]').element as HTMLTextAreaElement).value)).toEqual(value)
    expect(w.emitted('update:modelValue')).toBeUndefined()
  })

  it('keeps an incomplete numeric editor when a new contract removes its field metadata', async () => {
    const field = { key: 'count', type: 'int' as const, required: true, description: '' }
    const w = mount(BoundValueField, { props: { modelValue: undefined, field, title: 'Count', owner, testId: 'count' } })
    await w.get('[data-testid="count"]').setValue('-')
    await w.setProps({ field: undefined })
    expect((w.get('[data-testid="count"]').element as HTMLInputElement).value).toBe('-')
    expect(w.emitted('update:modelValue')).toBeUndefined()
  })

})

it('treats a prototype-named unset parameter as absent and keeps its invalid state visible', async () => {
  const w = mount(NodeValueFieldsV2, { props: { modelValue: {}, keys: ['__proto__'], section: 'inputs', nodeType: 'python', dynamic: true } })
  expect(w.text()).toContain('未设置')
  await w.get('[data-testid="fixed-type"]').setValue('int')
  await w.get('[data-testid="inputs-__proto__"]').setValue('-')
  expect(w.emitted('draft-validity')?.at(-1)).toEqual([true])
})

it.each([['object', undefined], ['list', undefined], ['object', 'kept'], ['list', 'kept']] as const)('initializes %s only after an explicit action and permits ordinary child editing (old value %s)', async (kind, original) => {
  const wrapper = mount(BoundValueField, { props: { modelValue: original, title: 'Body', testId: 'body' } })
  await wrapper.get('[data-testid="fixed-type"]').setValue(kind)
  expect(wrapper.emitted('update:modelValue')).toBeUndefined()
  await wrapper.get('[data-testid="initialize-body"]').trigger('click')
  const empty = kind === 'object' ? {} : []
  expect(wrapper.emitted('update:modelValue')!.at(-1)).toEqual([empty])
  await wrapper.setProps({ modelValue: empty })
  expect(wrapper.get('[data-testid="body-add"]').attributes('disabled')).toBeUndefined()
  if (kind === 'object') await wrapper.get('[data-testid="body-new-key"]').setValue('answer')
  await wrapper.get('[data-testid="body-add"]').trigger('click')
  expect(wrapper.emitted('update:modelValue')!.at(-1)).toEqual([kind === 'object' ? { answer: '' } : ['']])
})
