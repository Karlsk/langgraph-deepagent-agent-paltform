// @vitest-environment happy-dom
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import FieldDefEditor from '@/views/workflow/panel/FieldDefEditor.vue'
import type { FieldDefDTO } from '@/workflow/v2Model'

const field: FieldDefDTO = { key: 'payload', type: 'object', required: true, default: { ok: true }, description: '', fields: [
  { key: 'count', type: 'int', required: false, default: 2, description: '' },
] }

describe('FieldDefEditor', () => {
  it('edits nested object fields and keeps JSON defaults typed', async () => {
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [field] } })
    await wrapper.find('[data-testid="field-payload-count-default"]').setValue('3')
    const value = wrapper.emitted('update:modelValue')!.at(-1)![0] as FieldDefDTO[]
    expect(value[0].fields?.[0].default).toBe(3)
    expect(value[0].default).toEqual({ ok: true })
    expect(field.fields?.[0].default).toBe(2)
  })

  it('rejects malformed default JSON without emitting an invalid field', async () => {
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [field] } })
    await wrapper.find('[data-testid="field-payload-default"]').setValue('{bad')
    expect(wrapper.text()).toContain('JSON')
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
  })

  it('adds a nested field to an object', async () => {
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [field] } })
    await wrapper.find('[data-testid="field-payload-add-child"]').trigger('click')
    const value = wrapper.emitted('update:modelValue')!.at(-1)![0] as FieldDefDTO[]
    expect(value[0].fields).toHaveLength(2)
  })

  it('clears object children when changing the field to a scalar', async () => {
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [field] } })
    await wrapper.find('[data-testid="field-payload-type"]').setValue('str')
    const value = wrapper.emitted('update:modelValue')!.at(-1)![0] as FieldDefDTO[]
    expect(value[0].type).toBe('str')
    expect(value[0].fields).toBeNull()
  })

  it.each([
    ['"hello"', 'hello'], ['true', true], ['[1,"x"]', [1, 'x']], ['null', null],
  ])('preserves default JSON type for %s', async (raw, expected) => {
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [field] } })
    await wrapper.find('[data-testid="field-payload-default"]').setValue(raw)
    const value = wrapper.emitted('update:modelValue')!.at(-1)![0] as FieldDefDTO[]
    expect(value[0].default).toEqual(expected)
  })

  it('updates required without changing other field properties', async () => {
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [field] } })
    await wrapper.find('[data-testid="field-payload-required"]').setValue(false)
    const value = wrapper.emitted('update:modelValue')!.at(-1)![0] as FieldDefDTO[]
    expect(value[0]).toMatchObject({ key: 'payload', type: 'object', required: false, default: { ok: true } })
  })

  it('clears nested draft errors when the object children are removed', async () => {
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [field] } })
    await wrapper.find('[data-testid="field-payload-count-default"]').setValue('{bad')
    expect(wrapper.emitted('draft-validity')!.at(-1)![0]).toBe(true)
    await wrapper.find('[data-testid="field-payload-type"]').setValue('str')
    expect(wrapper.emitted('draft-validity')!.at(-1)![0]).toBe(false)
  })

  it('keeps an invalid draft through rename and clears validity when the renamed row is removed', async () => {
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [field] } })
    await wrapper.find('[data-testid="field-payload-default"]').setValue('{bad')
    await wrapper.find('[data-testid="field-payload-key"]').setValue('renamed')
    const renamed = wrapper.emitted('update:modelValue')!.at(-1)![0] as FieldDefDTO[]
    await wrapper.setProps({ modelValue: renamed })
    expect((wrapper.find('[data-testid="field-renamed-default"]').element as HTMLTextAreaElement).value).toBe('{bad')
    expect(wrapper.text()).toContain('默认值必须是有效 JSON')
    await wrapper.find('.field-def-editor__row button.app-btn--danger').trigger('click')
    expect(wrapper.emitted('draft-validity')!.at(-1)![0]).toBe(false)
  })

  it('keeps a nested invalid draft through parent and child renames, then accepts correction', async () => {
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [field] } })
    await wrapper.find('[data-testid="field-payload-count-default"]').setValue('{bad')
    await wrapper.find('[data-testid="field-payload-key"]').setValue('renamed')
    await wrapper.setProps({ modelValue: wrapper.emitted('update:modelValue')!.at(-1)![0] as FieldDefDTO[] })
    await wrapper.find('[data-testid="field-renamed-count-key"]').setValue('total')
    await wrapper.setProps({ modelValue: wrapper.emitted('update:modelValue')!.at(-1)![0] as FieldDefDTO[] })
    expect((wrapper.find('[data-testid="field-renamed-total-default"]').element as HTMLTextAreaElement).value).toBe('{bad')
    await wrapper.find('[data-testid="field-renamed-total-default"]').setValue('4')
    expect(wrapper.emitted('draft-validity')!.at(-1)![0]).toBe(false)
  })

  it('shows an authoritative external default after a successful local parse', async () => {
    const simple: FieldDefDTO = { key: 'a', type: 'str', required: true, default: null, description: '' }
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [simple] } })
    await wrapper.find('[data-testid="field-a-default"]').setValue('"first"')
    await wrapper.setProps({ modelValue: [{ ...simple, default: 'first' }] })
    await wrapper.setProps({ modelValue: [{ ...simple, default: 'second' }] })
    expect((wrapper.find('[data-testid="field-a-default"]').element as HTMLTextAreaElement).value).toBe('"second"')
  })

  it.each(['reorder', 'prepend'])('keeps invalid text attached to its field after external %s', async (operation) => {
    const a: FieldDefDTO = { key: 'a', type: 'str', required: true, default: 'a', description: '' }
    const b: FieldDefDTO = { ...a, key: 'b', default: 'b' }
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [a, b] } })
    await wrapper.find('[data-testid="field-a-default"]').setValue('{bad')
    const replacement = operation === 'reorder' ? [b, a] : [{ ...a, key: 'c', default: 'c' }, a, b]
    await wrapper.setProps({ modelValue: JSON.parse(JSON.stringify(replacement)) })
    expect((wrapper.find('[data-testid="field-a-default"]').element as HTMLTextAreaElement).value).toBe('{bad')
    expect((wrapper.find('[data-testid="field-b-default"]').element as HTMLTextAreaElement).value).toBe('"b"')
    if (operation === 'prepend') expect((wrapper.find('[data-testid="field-c-default"]').element as HTMLTextAreaElement).value).toBe('"c"')
    expect(wrapper.emitted('draft-validity')!.at(-1)![0]).toBe(true)
  })

  it('clears errors for an externally deleted row', async () => {
    const a: FieldDefDTO = { key: 'a', type: 'str', required: true, default: null, description: '' }
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [a, { ...a, key: 'b' }] } })
    await wrapper.find('[data-testid="field-b-default"]').setValue('{bad')
    await wrapper.setProps({ modelValue: [{ ...a }] })
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.emitted('draft-validity')!.at(-1)![0]).toBe(false)
  })

  it.each(['scalar', 'empty children', 'delete parent'])('clears nested errors after external %s', async (operation) => {
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [field] } })
    await wrapper.find('[data-testid="field-payload-count-default"]').setValue('{bad')
    const modelValue: FieldDefDTO[] = operation === 'delete parent' ? [] : [{ ...field, ...(operation === 'scalar' ? { type: 'str' as const, fields: null } : { fields: [] }) }]
    await wrapper.setProps({ modelValue })
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.emitted('draft-validity')!.at(-1)![0]).toBe(false)
  })

  it('clears an unmatched external rename instead of moving its draft to a different field', async () => {
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [field] } })
    await wrapper.find('[data-testid="field-payload-default"]').setValue('{bad')
    await wrapper.setProps({ modelValue: [{ ...field, key: 'external' }] })
    expect((wrapper.find('[data-testid="field-external-default"]').element as HTMLTextAreaElement).value).toBe('{"ok":true}')
    expect(wrapper.emitted('draft-validity')!.at(-1)![0]).toBe(false)
  })

  it('preserves invalid text through a cloned echo of its own edit and rename', async () => {
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [field] } })
    await wrapper.find('[data-testid="field-payload-default"]').setValue('{bad')
    await wrapper.find('[data-testid="field-payload-required"]').setValue(false)
    await wrapper.setProps({ modelValue: JSON.parse(JSON.stringify(wrapper.emitted('update:modelValue')!.at(-1)![0])) })
    await wrapper.find('[data-testid="field-payload-key"]').setValue('renamed')
    await wrapper.setProps({ modelValue: JSON.parse(JSON.stringify(wrapper.emitted('update:modelValue')!.at(-1)![0])) })
    expect((wrapper.find('[data-testid="field-renamed-default"]').element as HTMLTextAreaElement).value).toBe('{bad')
    expect(wrapper.emitted('draft-validity')!.at(-1)![0]).toBe(true)
  })


  it('drops ambiguous duplicate-key drafts during external replacement', async () => {
    const a: FieldDefDTO = { key: 'a', type: 'str', required: true, default: 'first', description: '' }
    const b: FieldDefDTO = { ...a, default: 'second' }
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [a, b] } })
    await wrapper.findAll('textarea')[0].setValue('{bad')
    await wrapper.setProps({ modelValue: [{ ...b }, { ...a }] })
    expect(wrapper.findAll('textarea').map((input) => input.element.value)).toEqual(['"second"', '"first"'])
    expect(wrapper.emitted('draft-validity')!.at(-1)![0]).toBe(false)
  })

  it('accepts an external authoritative default over an invalid local draft', async () => {
    const wrapper = mount(FieldDefEditor, { props: { modelValue: [field] } })
    await wrapper.find('[data-testid="field-payload-default"]').setValue('{bad')
    await wrapper.setProps({ modelValue: [{ ...field, default: { accepted: true } }] })
    expect((wrapper.find('[data-testid="field-payload-default"]').element as HTMLTextAreaElement).value).toBe('{"accepted":true}')
    expect(wrapper.emitted('draft-validity')!.at(-1)![0]).toBe(false)
  })

})

it('limits newly added object fields to three levels and gives list no element schema', async () => {
  const value: FieldDefDTO[] = [{ key: 'one', type: 'object', required: true, description: '', fields: [{ key: 'two', type: 'object', required: true, description: '', fields: [{ key: 'three', type: 'object', required: true, description: '', fields: [] }, { key: 'rows', type: 'list', required: true, description: '' }] }] }]
  const w = mount(FieldDefEditor, { props: { modelValue: value } })
  expect(w.get('[data-testid="field-one-two-three-add-child"]').attributes('disabled')).toBeDefined()
  expect(w.find('[data-testid="field-one-two-rows-add-child"]').exists()).toBe(false)
  await w.get('[data-testid="field-one-two-three-add-child"]').trigger('click')
  expect(w.emitted('update:modelValue')).toBeUndefined()
})
