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
})
