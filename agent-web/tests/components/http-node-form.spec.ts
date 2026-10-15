// @vitest-environment happy-dom
import { advancedEditor, advancedValue } from '../helpers/bindingEditor'
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import HttpNodeForm from '@/views/workflow/panel/HttpNodeForm.vue'
describe('HTTP v2 ports', () => {
  it('round-trips headers as structured input without inventing v1 config fields', async () => {
    const inputs = { url: 'https://example.test', headers: { Authorization: 'Bearer ${config.token}', 'X-Count': 1 } }
    const wrapper = mount(HttpNodeForm, { props: { config: { timeout: 7, max_retries: 2 }, inputs } })
    await advancedEditor(wrapper, 'inputs-headers')
    expect(JSON.parse((wrapper.get('[data-testid="inputs-headers"]').element as HTMLTextAreaElement).value)).toEqual(inputs.headers)
    await advancedValue(wrapper, 'inputs-headers', '{"X-Next": {"ref":["input","token"]}}')
    expect(wrapper.emitted('update:inputs')?.[0]).toEqual([{ ...inputs, headers: { 'X-Next': { ref: ['input', 'token'] } } }])
    expect(wrapper.emitted('update:config')).toBeUndefined()
    expect(wrapper.html()).not.toContain('body_template')
    expect(wrapper.html()).not.toContain('response_path')
  })
  it('retains invalid JSON with a blocking validity event, then recovers', async () => {
    const wrapper = mount(HttpNodeForm, { props: { config: {}, inputs: { headers: {} } } })
    await advancedValue(wrapper, 'inputs-headers', '{broken')
    expect(wrapper.emitted('update:inputs')).toBeUndefined()
    expect(wrapper.emitted('draft-validity')?.at(-1)).toEqual([true])
    expect((wrapper.get('[data-testid="inputs-headers"]').element as HTMLTextAreaElement).value).toBe('{broken')
    await advancedValue(wrapper, 'inputs-headers', '{}')
    expect(wrapper.emitted('draft-validity')?.at(-1)).toEqual([false])
  })
  it('edits transport config without discarding unseen fields', async () => {
    const wrapper = mount(HttpNodeForm, { props: { config: { timeout: 7, max_retries: 2, mock_enabled: true }, inputs: {} } })
    await advancedValue(wrapper, 'config-mock_responses', '{"GET https://example.test":"ok"}')
    expect(wrapper.emitted('update:config')?.[0]).toEqual([{ timeout: 7, max_retries: 2, mock_enabled: true, mock_responses: { 'GET https://example.test': 'ok' } }])
  })
  it('synchronizes external inputs and disables readonly editing', async () => {
    const wrapper = mount(HttpNodeForm, { props: { config: {}, inputs: { headers: {} } } })
    await advancedEditor(wrapper, 'inputs-headers')
    await wrapper.setProps({ inputs: { headers: { X: 'new' } }, readonly: true })
    expect(JSON.parse((wrapper.get('[data-testid="inputs-headers"]').element as HTMLTextAreaElement).value)).toEqual({ X: 'new' })
    expect(wrapper.get('[data-testid="inputs-headers"]').attributes('readonly')).toBeDefined()
    await wrapper.get('[data-testid="inputs-headers"]').setValue('{}')
    expect(wrapper.emitted('update:inputs')).toBeUndefined()
  })
})
