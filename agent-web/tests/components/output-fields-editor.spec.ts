// @vitest-environment happy-dom
/**
 * OutputFieldsEditor 组件测试：类型徽标纯推导、行内 V-23 预警与一键填充、
 * 必填只读徽标、picker 选择自动补名称、增删字段与 draft-validity。
 */
import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import type { Component } from 'vue'

vi.mock('@/views/workflow/panel/VariablePickerV2.vue', () => ({ default: {
  name: 'VariablePickerV2',
  props: ['definition', 'catalog', 'readonly'],
  emits: ['select'],
  template: '<div data-testid="variable-picker"></div>',
} }))

import VariablePickerV2 from '@/views/workflow/panel/VariablePickerV2.vue'
import OutputFieldsEditor from '@/views/workflow/panel/OutputFieldsEditor.vue'
import { createBlankWorkflow, type EdgeV2DTO, type FieldDefDTO, type NodeV2DTO, type OutputFieldDraftDTO, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

function node(key: string, type = 'llm'): NodeV2DTO {
  return { key, type, name: key, inputs: {}, config: {}, outputs: [], is_answer: false }
}
function edge(source: string, target: string): EdgeV2DTO {
  return { source, target, condition: null, label: null }
}
function field(key: string, type: FieldDefDTO['type'] = 'str', overrides: Partial<FieldDefDTO> = {}): FieldDefDTO {
  return { key, type, required: true, default: null, description: '', ...overrides }
}
function definition(overrides: Partial<WorkflowDefinitionV2DTO> = {}): WorkflowDefinitionV2DTO {
  return { ...createBlankWorkflow('flow', 'task'), nodes: [node('llm_1'), node('http_1', 'http')], edges: [edge('llm_1', 'END'), edge('http_1', 'END')], ...overrides }
}
function mountEditor(fields: OutputFieldDraftDTO[], overrides: Partial<WorkflowDefinitionV2DTO> = {}, readonly = false) {
  return mount(OutputFieldsEditor as Component, {
    props: { definition: definition(overrides), catalog: null, fields, readonly },
  })
}
const REF = ['nodes', 'llm_1', 'outputs', 'response']

describe('OutputFieldsEditor 输出字段编辑器', () => {
  it('类型徽标由引用推导，不可编辑', () => {
    const wrapper = mountEditor([{ key: 'response', ref: REF, description: '' }])
    expect(wrapper.get('[data-testid="output-field-0-type"]').text()).toBe('str · 来自 llm_1.response')
    expect(wrapper.findAll('select[data-testid="output-field-0-type"]')).toHaveLength(0)
    expect(wrapper.get('[data-testid="output-field-0-ref"]').text()).toBe('${nodes.llm_1.outputs.response}')
  })

  it('引用 http 终端的 status_code 推导为 int', () => {
    const wrapper = mountEditor([{ key: 'status_code', ref: ['nodes', 'http_1', 'outputs', 'status_code'], description: '' }])
    expect(wrapper.get('[data-testid="output-field-0-type"]').text()).toBe('int · 来自 http_1.status_code')
  })

  it('未命中契约回落 str 并给 UNRESOLVED 提示', () => {
    const wrapper = mountEditor([{ key: 'payload', ref: ['nodes', 'py', 'outputs', 'payload'], description: '' }],
      { nodes: [node('py', 'python')], edges: [edge('py', 'END')] })
    expect(wrapper.get('[data-testid="output-field-0-type"]').text()).toBe('str · 未命中契约')
    expect(wrapper.find('[data-testid="output-field-0-issue-UNRESOLVED"]').exists()).toBe(true)
  })

  it('名称与引用键不同：预警 + 一键用引用键填充', async () => {
    const wrapper = mountEditor([{ key: 'answer', ref: REF, description: '' }])
    expect(wrapper.get('[data-testid="output-field-0-issue-KEY_MISMATCH"]').text()).toContain('OUTPUT_KEY_UNPROJECTED')
    await wrapper.get('[data-testid="output-field-0-fill"]').trigger('click')
    expect(wrapper.emitted('update:fields')!.at(-1)![0]).toEqual([{ key: 'response', ref: REF, description: '' }])
  })

  it('必填是只读徽标（继承 definition.outputs），没有勾选框', () => {
    const wrapper = mountEditor([{ key: 'response', ref: REF, description: '' }], { outputs: [field('response', 'str', { required: true })] })
    expect(wrapper.get('[data-testid="output-field-0-required"]').text()).toContain('必填')
    expect(wrapper.findAll('input[type="checkbox"]')).toHaveLength(0)
  })

  it('picker 选择引用时自动补名称；已有名称不覆盖', async () => {
    const wrapper = mountEditor([{ key: '', ref: null, description: '' }])
    wrapper.getComponent(VariablePickerV2).vm.$emit('select', { ref: ['nodes', 'http_1', 'outputs', 'status_code'] })
    expect(wrapper.emitted('update:fields')!.at(-1)![0]).toEqual([
      { key: 'status_code', ref: ['nodes', 'http_1', 'outputs', 'status_code'], description: '' },
    ])

    const named = mountEditor([{ key: 'answer', ref: null, description: '' }])
    named.getComponent(VariablePickerV2).vm.$emit('select', '${nodes.llm_1.outputs.response}')
    expect(named.emitted('update:fields')!.at(-1)![0]).toEqual([{ key: 'answer', ref: REF, description: '' }])
  })

  it('添加字段先落一个空名称行，空白行只是 warning 不阻断保存', async () => {
    const wrapper = mountEditor([{ key: 'response', ref: REF, description: '' }])
    await wrapper.get('[data-testid="output-field-add"]').trigger('click')
    const next = wrapper.emitted('update:fields')!.at(-1)![0] as OutputFieldDraftDTO[]
    expect(next).toEqual([{ key: 'response', ref: REF, description: '' }, { key: '', ref: null, description: '' }])
    await wrapper.setProps({ fields: next })
    expect(wrapper.emitted('draft-validity')!.at(-1)![0]).toBe(false)
    expect(wrapper.find('[data-testid="output-field-1-issue-EMPTY_KEY"]').attributes('role')).toBeUndefined()
  })

  it('删除字段与说明写回', async () => {
    const fields: OutputFieldDraftDTO[] = [{ key: 'response', ref: REF, description: '' }, { key: 'model', ref: ['nodes', 'llm_1', 'outputs', 'model'], description: '' }]
    const wrapper = mountEditor(fields)
    await wrapper.get('[data-testid="output-field-1-remove"]').trigger('click')
    expect(wrapper.emitted('update:fields')!.at(-1)![0]).toEqual([fields[0]])
    // props 是唯一真源：父组件没有回流时，说明写回仍基于当前 props.fields。
    await wrapper.get('[data-testid="output-field-0-description"]').setValue('答复')
    expect(wrapper.emitted('update:fields')!.at(-1)![0]).toEqual([{ ...fields[0], description: '答复' }, fields[1]])
  })

  it('同名字段推导出不同类型时报 error 级 DUPLICATE_TYPE', () => {
    const wrapper = mount(OutputFieldsEditor as Component, {
      props: { definition: definition(), catalog: null, fields: [{ key: 'v', ref: REF, description: '' }], conflicts: new Set(['v']) },
    })
    expect(wrapper.find('[data-testid="output-field-0-issue-DUPLICATE_TYPE"]').attributes('role')).toBe('alert')
  })

  it('readonly 下没有增删按钮，输入框禁用', () => {
    const wrapper = mountEditor([{ key: 'response', ref: REF, description: '' }], {}, true)
    expect(wrapper.find('[data-testid="output-field-add"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="output-field-0-remove"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="output-field-0-key"]').attributes('disabled')).toBeDefined()
  })
})

it('semantic missing references stay editable and are reported separately from syntax drafts', () => {
  const wrapper = mountEditor([{ key: 'answer', ref: ['nodes', 'removed', 'outputs', 'answer'], description: '' }])
  expect(wrapper.emitted('draft-validity')?.at(-1)?.[0]).toBe(false)
  expect(wrapper.emitted('semantic-validity')?.at(-1)?.[0]).toBe(false)
  // Existing v2 UNRESOLVED is a warning; no V-23 tightening in spec 01.
  expect(wrapper.get('[data-testid="output-field-0-key"]').attributes('disabled')).toBeUndefined()
})


it('a blocking semantic conflict does not lock field editing', async () => {
  const wrapper = mountEditor([{ key: 'response', ref: REF, description: '' }])
  await wrapper.setProps({ conflicts: new Set(['response']) })
  expect(wrapper.emitted('draft-validity')?.at(-1)?.[0]).toBe(false)
  expect(wrapper.emitted('semantic-validity')?.at(-1)?.[0]).toBe(true)
})
