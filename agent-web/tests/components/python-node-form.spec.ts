// @vitest-environment happy-dom
import { advancedValue } from '../helpers/bindingEditor'
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import PythonNodeForm from '@/views/workflow/panel/PythonNodeForm.vue'
const code = 'def main(x):\n    return {"result": x}'
describe('Python v2 ports', () => {
  it('edits code and preserves sandboxed config without a legacy input mapping', async () => {
    const wrapper = mount(PythonNodeForm, { props: { config: { code, sandboxed: true }, inputs: { x: { ref: ['input', 'x'] } } } })
    await wrapper.get('[data-testid="config-code"]').setValue(code + '\n')
    expect(wrapper.emitted('update:config')?.[0]).toEqual([{ code: code + '\n', sandboxed: true }])
    expect(wrapper.find('[data-testid="config-entry"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="config-inputs"]').exists()).toBe(false)
  })
  it('adds typed inputs and removes parameters without inventing state dot paths', async () => {
    const wrapper = mount(PythonNodeForm, { props: { config: { code }, inputs: { x: 2 } } })
    await wrapper.get('[data-testid="inputs-new-key"]').setValue('items')
    await wrapper.get('[data-testid="inputs-add"]').trigger('click')
    expect(wrapper.emitted('update:inputs')?.at(-1)).toEqual([{ x: 2, items: null }])
    await advancedValue(wrapper, 'inputs-x', '[1,2]')
    expect(wrapper.emitted('update:inputs')?.at(-1)).toEqual([{ x: [1, 2] }])
    await wrapper.findAll('button').find(button => button.attributes('data-testid') === 'clear-inputs-x')!.trigger('click')
    expect(wrapper.emitted('update:inputs')?.at(-1)).toEqual([{}])
  })
  it('documents main/outputs, allowlisted imports and backend limits without legacy state mode', () => {
    const wrapper = mount(PythonNodeForm, { props: { config: { code }, inputs: {} } })
    for (const text of ['def main', 'dict', 'outputs', 'json', 'datetime', 'functools', 'socket', '文件', '网络', '超时', '内存', '422']) expect(wrapper.text()).toContain(text)
    expect(wrapper.text()).not.toContain('旧模式')
    expect(wrapper.text()).not.toContain('state 字典')
  })
  it('synchronizes code and prevents readonly mutations', async () => {
    const wrapper = mount(PythonNodeForm, { props: { config: { code }, readonly: true } })
    await wrapper.setProps({ config: { code: 'def main(): return {}' } })
    expect((wrapper.get('[data-testid="config-code"]').element as HTMLTextAreaElement).value).toBe('def main(): return {}')
    await wrapper.get('[data-testid="config-code"]').setValue('changed')
    expect(wrapper.emitted('update:config')).toBeUndefined()
  })
})
