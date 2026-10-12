// @vitest-environment happy-dom
/**
 * IoSchemaDialog 组件测试：open(io) 切换标题与字段、chat 锁输入、
 * task 空输出告警、patch 通路与 add-answer 快捷键。
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { Component } from 'vue'

import IoSchemaDialog from '@/views/workflow/IoSchemaDialog.vue'
import FieldDefEditor from '@/views/workflow/panel/FieldDefEditor.vue'
import { createBlankWorkflow, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

const stubs = { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } }

const FIELD = { key: 'query', type: 'str' as const, required: true, default: null, description: '' }

function definition(overrides: Partial<WorkflowDefinitionV2DTO> = {}): WorkflowDefinitionV2DTO {
  return { ...createBlankWorkflow('flow', 'task'), inputs: [FIELD], outputs: [FIELD], ...overrides }
}

function mountOpened(overrides: Partial<WorkflowDefinitionV2DTO> = {}) {
  return mount(IoSchemaDialog as Component, { props: { definition: definition(overrides) }, global: { stubs } })
}

async function openAs(wrapper: ReturnType<typeof mountOpened>, io: 'input' | 'output') {
  ;(wrapper.vm as unknown as { open: (slot: 'input' | 'output') => void }).open(io)
  await wrapper.vm.$nextTick()
}

describe('IoSchemaDialog 伪节点 Schema 弹窗', () => {
  it('open("input") 展示输入字段编辑器，open("output") 切到输出', async () => {
    const wrapper = mountOpened()
    await openAs(wrapper, 'input')
    expect(wrapper.get('[data-testid="io-schema-title"]').text()).toBe('输入字段')
    await openAs(wrapper, 'output')
    expect(wrapper.get('[data-testid="io-schema-title"]').text()).toBe('输出字段')
  })

  it('chat 下输入编辑器只读并提示 KIND_INPUTS_FORBIDDEN', async () => {
    const wrapper = mountOpened({ kind: 'chat', inputs: [FIELD], outputs: [] })
    await openAs(wrapper, 'input')
    expect(wrapper.get('[role="alert"]').text()).toContain('KIND_INPUTS_FORBIDDEN')
    const fieldKey = wrapper.find('[data-testid="field-query-key"]')
    if (fieldKey.exists()) expect(fieldKey.attributes('disabled')).toBeDefined()
  })

  it('task 空输出显示告警但不阻断编辑', async () => {
    const wrapper = mountOpened({ outputs: [] })
    await openAs(wrapper, 'output')
    expect(wrapper.get('[role="alert"]').text()).toContain('KIND_OUTPUTS_REQUIRED')
    expect(wrapper.find('[data-testid="field-query-key"]').exists()).toBe(false)
  })

  it('chat 输出提供添加 answer 快捷按钮', async () => {
    const wrapper = await mountOpened({ kind: 'chat', outputs: [] })
    await openAs(wrapper, 'output')
    await wrapper.get('[data-testid="io-add-answer"]').trigger('click')
    expect(wrapper.emitted('patch')!.at(-1)![0]).toEqual({
      outputs: [{ key: 'answer', type: 'str', required: true, default: null, description: '' }],
    })
  })

  it('字段编辑经 FieldDefEditor patch 到 inputs / outputs', async () => {
    const wrapper = await mountOpened()
    await openAs(wrapper, 'input')
    const editor = wrapper.getComponent(FieldDefEditor)
    editor.vm.$emit('update:modelValue', [{ ...FIELD, key: 'renamed' }])
    await wrapper.vm.$nextTick()
    expect(wrapper.emitted('patch')!.at(-1)![0]).toEqual({ inputs: [{ ...FIELD, key: 'renamed' }] })
    editor.vm.$emit('draft-validity', true)
    await wrapper.vm.$nextTick()
    expect(wrapper.emitted('draft-validity')!.at(-1)![0]).toBe(true)
  })
})
