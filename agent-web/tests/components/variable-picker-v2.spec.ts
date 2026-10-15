// @vitest-environment happy-dom
import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import VariablePickerV2 from '@/views/workflow/panel/VariablePickerV2.vue'
import { createBlankWorkflow, type VariableCatalogDTO } from '@/workflow/v2Model'
const validate = vi.hoisted(() => vi.fn())
vi.mock('@/api/workflow', () => ({ validateWorkflow: validate }))
const field = { key: 'question', type: 'str' as const, required: true, default: null, description: '' }
const definition = { ...createBlankWorkflow('new', 'task'), inputs: [field], config: { limit: 4 } }
const catalog: VariableCatalogDTO = { sys: [], input: [{ path: ['input', 'verified'], type: 'str', description: 'verified' }], config: [], state: [], nodes: {} }
describe('v2 variable picker', () => {
  it('offers draft candidates before preview and emits canonical ref and template', async () => {
    const wrapper = mount(VariablePickerV2, { props: { definition, catalog: null } })
    expect(wrapper.text()).toContain('暂定')
    await wrapper.get('[data-testid="variable-path"]').setValue('["input","question"]')
    await wrapper.get('[data-testid="insert-ref"]').trigger('click')
    expect(wrapper.emitted('select')?.[0]).toEqual([{ ref: ['input', 'question'] }])
    await wrapper.get('[data-testid="insert-template"]').trigger('click')
    expect(wrapper.emitted('select')?.[1]).toEqual(['${input.question}'])
  })
  it('switches to server catalog and never labels provisional items authoritative', async () => {
    const wrapper = mount(VariablePickerV2, { props: { definition, catalog: null } })
    await wrapper.setProps({ catalog })
    expect(wrapper.text()).toContain('声明目录')
    expect(wrapper.text()).not.toContain('权威')
    expect(wrapper.text()).toContain('input.verified')
    expect(wrapper.text()).not.toContain('input.question')
    await wrapper.setProps({ catalog: null })
    expect(wrapper.text()).toContain('暂定')
    expect(wrapper.text()).toContain('input.question')
  })
  it('expands object fields but never JSON internals or secrets', () => {
    const wrapper = mount(VariablePickerV2, { props: { catalog: null, definition: { ...definition, inputs: [{ ...field, type: 'object', fields: [{ ...field, key: 'child' }] }, { ...field, key: 'raw', type: 'json' }], secrets: { token: { env: 'TOKEN' } } } } })
    expect(wrapper.text()).toContain('input.question.child')
    expect(wrapper.text()).toContain('input.raw')
    expect(wrapper.text()).not.toContain('secrets.token')
  })
})
it('does not create ambiguous templates for a config key containing dots', async () => {
  const wrapper = mount(VariablePickerV2, { props: { definition: { ...definition, config: { 'a.b': 1 } }, catalog: null } })
  await wrapper.get('[data-testid="variable-path"]').setValue('["config","a.b"]')
  expect(wrapper.get('[data-testid="insert-template"]').attributes('disabled')).toBeDefined()
  await wrapper.get('[data-testid="insert-ref"]').trigger('click')
  expect(wrapper.emitted('select')?.[0]).toEqual([{ ref: ['config', 'a.b'] }])
})
it('draft chat/loop candidates expose history, cursor, declared state and default node outputs', () => {
  const wrapper = mount(VariablePickerV2, { props: { catalog: null, definition: {
    ...definition, kind: 'chat', state: { rows: { type: 'list', default: [], reducer: 'add' } },
    nodes: [
      { key: 'loop_a', type: 'loop', name: '', inputs: {}, config: {}, outputs: [], is_answer: false },
      { key: 'model', type: 'llm', name: '', inputs: {}, config: {}, outputs: [], is_answer: false },
    ],
  } } })
  for (const candidate of ['input.query', 'sys.history', 'sys.iteration_index', 'sys.iteration_item', 'state.rows', 'model.tokens.in', 'loop_a.collected', 'nodes.model.meta.finished_at']) expect(wrapper.text()).toContain(candidate)
  // 空展示名回落 key；输出条目不再显示 nodes.<key>.outputs 前缀。
  expect(wrapper.text()).not.toContain('nodes.model.outputs')
  expect(wrapper.text()).not.toContain('input.question')
})
it('uses authoritative node metadata and makes readonly selection nonmutating', async () => {
  const wrapper = mount(VariablePickerV2, { props: { definition, readonly: true, catalog: { ...catalog, nodes: { upstream: { key: 'upstream', kind: 'custom', outputs: [{ path: ['nodes', 'upstream', 'outputs', 'data'], type: 'json', description: '' }], meta: [{ path: ['nodes', 'upstream', 'meta', 'finished_at'], type: 'str', description: '' }], scope: 'global', loop_key: null } } } } })
  expect(wrapper.text()).toContain('nodes.upstream.meta.finished_at')
  await wrapper.get('[data-testid="insert-ref"]').trigger('click')
  expect(wrapper.emitted('select')).toBeUndefined()
})

it('groups and searches scoped results, explains disabled entries and retains a missing current binding', async () => {
  const consumer = { node_key: 'writer', field_path: ['nodes', '0', 'inputs', 'user_prompt'], phase: 'input' as const, binding_mode: 'ref' as const }
  const entries = [
    { path: ['input', 'question'], label: 'input.question', source: 'input', type: 'str', available: true, reason: null, declaration_path: ['inputs', '0'] },
    { path: ['nodes', 'future', 'outputs', 'response'], label: 'Future.response', source: 'node', type: 'str', available: false, reason: 'REF_DOWNSTREAM', declaration_path: ['nodes', '1', 'outputs'] },
  ]
  validate.mockResolvedValue({ definition, catalog, warnings: [], candidates: { revision: 'a'.repeat(64), entries } })
  const wrapper = mount(VariablePickerV2, { props: { definition, catalog: null, consumer, currentPath: ['nodes', 'deleted', 'outputs', 'text'] } })
  await flushPromises()
  expect(validate).toHaveBeenCalledWith({ definition, consumer })
  expect(wrapper.text()).toContain('权威')
  expect(wrapper.text()).toContain('后续节点尚未执行')
  expect(wrapper.findAll('optgroup').map(group => group.attributes('label'))).toEqual(['工作流输入', '节点输出'])
  expect(wrapper.get('[data-testid="current-binding"]').text()).toContain('deleted.text')
  expect(wrapper.get('[data-testid="insert-ref"]').attributes('disabled')).toBeDefined()
  await wrapper.get('[data-testid="variable-search"]').setValue('future')
  expect(wrapper.findAll('option').some(option => option.text().includes('input.question'))).toBe(false)
  const future = wrapper.findAll('option').find(option => option.text().includes('Future.response'))!
  expect(future.attributes('disabled')).toBeDefined()
  await wrapper.setProps({ definition: { ...definition, description: 'new draft' } })
  expect(wrapper.text()).not.toContain('权威')
  expect(wrapper.get('[data-testid="current-binding"]').text()).toContain('deleted.text')
})
