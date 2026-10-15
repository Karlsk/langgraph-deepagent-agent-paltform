// @vitest-environment happy-dom
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import PromptTextarea from '@/views/workflow/panel/PromptTextarea.vue'
import { createBlankWorkflow } from '@/workflow/v2Model'

function editor(modelValue: unknown, extra: Record<string, unknown> = {}) {
  return mount(PromptTextarea, {
    props: { modelValue, title: 'SYSTEM', testId: 'inputs-system_prompt', definition: createBlankWorkflow('wf', 'task'), ...extra },
  })
}
function last(wrapper: ReturnType<typeof editor>): unknown {
  const events = wrapper.emitted('update:modelValue')
  return events?.at(-1)?.[0]
}

describe('PromptTextarea plain-text mode', () => {
  it('writes raw text without JSON quoting and counts characters', async () => {
    const wrapper = editor('')
    const raw = '你是一个DAG执行调度Agent。\n下一步：${input.todoList}\n```json\n{"next_step": "x"}\n```'
    await wrapper.get('[data-testid="inputs-system_prompt"]').setValue(raw)
    expect(last(wrapper)).toBe(raw)
    expect(wrapper.get('[data-testid="inputs-system_prompt-count"]').text()).toBe(String(raw.length))
    expect(wrapper.text()).not.toContain('请输入有效 JSON')
  })
  it('emits draft-change for toolbar invalidation hooks', async () => {
    const wrapper = editor('a')
    await wrapper.get('[data-testid="inputs-system_prompt"]').setValue('ab')
    expect(wrapper.emitted('draft-change')?.length).toBeGreaterThan(0)
  })
  it('stays silent when readonly', async () => {
    const wrapper = editor('a', { readonly: true })
    await wrapper.get('[data-testid="inputs-system_prompt"]').setValue('ab')
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
  })
})

describe('PromptTextarea ref chip mode', () => {
  it('shows the ref path and switches back to empty text on demand', async () => {
    const wrapper = editor({ ref: ['sys', 'run_id'] })
    expect(wrapper.get('[data-testid="inputs-system_prompt-ref-chip"]').text()).toBe('{{ sys.run_id }}')
    expect(wrapper.find('[data-testid="inputs-system_prompt"]').exists()).toBe(false)
    await wrapper.get('button').trigger('click')
    expect(last(wrapper)).toBe('')
  })
})

describe('PromptTextarea JSON fallback mode', () => {
  it('keeps the JSON protocol for non-string non-ref values', async () => {
    const wrapper = editor(42)
    expect((wrapper.get('[data-testid="inputs-system_prompt"]').element as HTMLTextAreaElement).value).toBe('42')
    await wrapper.get('[data-testid="inputs-system_prompt"]').setValue('{"a": 1}')
    expect(last(wrapper)).toEqual({ a: 1 })
  })
  it('retains the draft and reports invalid JSON', async () => {
    const wrapper = editor(42)
    await wrapper.get('[data-testid="inputs-system_prompt"]').setValue('{"a":')
    expect(wrapper.get('[role="alert"]').text()).toContain('请输入有效 JSON')
    expect(last(wrapper)).toBeUndefined()
  })
})

describe('PromptTextarea variable picker', () => {
  it('replaces the selected text and restores the caret after inserting a template', async () => {
    let wrapper: ReturnType<typeof editor>
    wrapper = editor('one old tail', { 'onUpdate:modelValue': (value: unknown) => wrapper.setProps({ modelValue: value }) })
    const textarea = wrapper.get('[data-testid="inputs-system_prompt"]')
    const element = textarea.element as HTMLTextAreaElement
    element.setSelectionRange(4, 7)
    await textarea.trigger('select')
    await wrapper.get('[data-testid="variable-path"]').setValue('["sys","run_id"]')
    await wrapper.get('[data-testid="insert-template"]').trigger('click')
    expect(last(wrapper)).toBe('one ${sys.run_id} tail')
    expect(element.selectionStart).toBe('one ${sys.run_id}'.length)
    expect(element.selectionEnd).toBe(element.selectionStart)
  })
  it('keeps a Chinese composition buffer through external patches and directory refresh', async () => {
    const wrapper = editor('原文')
    const textarea = wrapper.get('[data-testid="inputs-system_prompt"]')
    await textarea.trigger('compositionstart')
    ;(textarea.element as HTMLTextAreaElement).value = '原文中文输入'
    await textarea.trigger('input', { isComposing: true })
    expect(last(wrapper)).toBeUndefined()
    await wrapper.setProps({ modelValue: '迟到更新', catalog: { sys: [], input: [], config: [], state: [], nodes: {} } })
    expect((textarea.element as HTMLTextAreaElement).value).toBe('原文中文输入')
    await textarea.trigger('compositionend')
    expect(last(wrapper)).toBe('原文中文输入')
  })
  it('preserves existing escaped templates and rejects a dollar at the insertion cursor', async () => {
    const wrapper = editor('$${input.literal} $ tail')
    const textarea = wrapper.get('[data-testid="inputs-system_prompt"]')
    const element = textarea.element as HTMLTextAreaElement
    const insertion = '$${input.literal} $'.length
    element.setSelectionRange(insertion, insertion)
    await textarea.trigger('select')
    await wrapper.get('[data-testid="variable-path"]').setValue('["sys","run_id"]')
    await wrapper.get('[data-testid="insert-template"]').trigger('click')
    expect(last(wrapper)).toBeUndefined()
    expect(element.value).toBe('$${input.literal} $ tail')
    expect(wrapper.get('[data-testid="prompt-insert-error"]').text()).toContain('转义')
  })
  it('appends templates to the current text', async () => {
    const wrapper = editor('cost ')
    await wrapper.get('[data-testid="variable-path"]').setValue('["sys","run_id"]')
    await wrapper.get('[data-testid="insert-template"]').trigger('click')
    expect(last(wrapper)).toBe('cost ${sys.run_id}')
  })
  it('refuses template append after a literal dollar and allows ref replacement', async () => {
    const wrapper = editor('cost: $')
    await wrapper.get('[data-testid="variable-path"]').setValue('["sys","run_id"]')
    await wrapper.get('[data-testid="insert-template"]').trigger('click')
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
    expect(wrapper.get('[data-testid="prompt-insert-error"]').text()).toContain('转义')
    await wrapper.get('[data-testid="insert-ref"]').trigger('click')
    expect(last(wrapper)).toEqual({ ref: ['sys', 'run_id'] })
  })
  it('hides the picker when showPicker is false', () => {
    const wrapper = editor('a', { showPicker: false })
    expect(wrapper.find('[data-testid="variable-path"]').exists()).toBe(false)
  })
})
