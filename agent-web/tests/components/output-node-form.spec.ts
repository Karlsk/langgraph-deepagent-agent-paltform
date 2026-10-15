// @vitest-environment happy-dom
import { advancedValue } from '../helpers/bindingEditor'
import { beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import OutputNodeForm from '@/views/workflow/panel/OutputNodeForm.vue'
import FieldDefEditor from '@/views/workflow/panel/FieldDefEditor.vue'
import { NODE_DESCRIPTORS_CONTEXT } from '@/composables/useNodeDescriptors'
import { shallowRef } from 'vue'
import descriptors from '../fixtures/node-descriptors.json'
import { createBlankWorkflow, type FieldDefDTO } from '@/workflow/v2Model'
vi.mock('element-plus', () => ({ ElMessage: vi.fn() }))
const d = () => {
  const def = createBlankWorkflow('formal', 'task')
  def.nodes = [{ key: 'out', type: 'output', name: '结果', inputs: { summary: 'hi', count: 0 }, config: {}, outputs: [], is_answer: false }]
  def.outputs = [{ key: 'summary', type: 'str', required: false, description: '摘要', default: 'old' }]
  return def
}
function form(readonly = false) {
  const def = d()
  return mount(OutputNodeForm, { props: { node: def.nodes[0], definition: def, readonly }, global: { provide: { [NODE_DESCRIPTORS_CONTEXT as symbol]: shallowRef(descriptors) } } })
}
beforeEach(() => vi.clearAllMocks())
it('来源支持字面量，结果必填和说明可显式改变，不回填业务值', async () => {
  const w = form()
  expect((w.get('[data-testid="result-summary-required"]').element as HTMLInputElement).checked).toBe(false)
  expect((w.get('[data-testid="result-count-required"]').element as HTMLInputElement).checked).toBe(true)
  await w.get('[data-testid="result-summary-required"]').setValue(true)
  const fields = w.emitted('update:flowOutputs')!.at(-1)![0] as FieldDefDTO[]
  expect(fields[0]).toMatchObject({ required: true, default: 'old', description: '摘要' })
  expect(w.emitted('update:node')).toBeUndefined()
})
it('只清除一个绑定及其声明，不删流字段', async () => {
  const w = form()
  const button = w.findAll('button').find(b => b.attributes('data-testid') === 'clear-inputs-summary')!
  await button.trigger('click')
  expect(w.emitted('update:node')!.at(-1)![0]).toEqual({ inputs: { count: 0 }, outputs: [{ key: 'count', type: 'int', required: true, default: null, description: '' }] })
  expect(w.emitted('update:flowOutputs')).toBeUndefined()
})
it('readonly无写入入口', async () => {
  const w = form(true)
  expect(w.find('[data-testid="inputs-add"]').exists()).toBe(false)
  expect(w.get('[data-testid="result-summary-required"]').attributes('disabled')).toBeDefined()
})
it('来源语法草稿和显式字段默认值草稿共同阻断关闭', async () => {
  const w = form()
  await advancedValue(w, 'inputs-summary', '{bad')
  w.getComponent(FieldDefEditor).vm.$emit('draft-validity', false)
  await flushPromises()
  expect(w.emitted('draft-validity')!.at(-1)![0]).toBe(true)
})
