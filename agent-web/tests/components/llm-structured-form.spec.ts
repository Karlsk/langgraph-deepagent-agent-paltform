// @vitest-environment happy-dom
import { beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import LlmNodeForm from '@/views/workflow/panel/LlmNodeForm.vue'
import NodeConfigPanel from '@/views/workflow/panel/NodeConfigPanel.vue'
import { createBlankWorkflow, type NodeV2DTO } from '@/workflow/v2Model'
vi.mock('@/api/provider', () => ({ listProviders: vi.fn().mockResolvedValue([]), listAllProviderModels: vi.fn().mockResolvedValue([]) }))
const number = { props: ['modelValue', 'disabled'], emits: ['update:modelValue', 'change'], template: '<input :value="modelValue ?? \'\'" :disabled="disabled" @input="$emit(\'update:modelValue\', $event.target.value === \'\' ? undefined : Number($event.target.value)); $emit(\'change\')" />' }
const stubs = { ElInputNumber: number, ElSelect: true, ElOption: true, ElOptionGroup: true }
const initial = (): NodeV2DTO => ({ key: 'generate', type: 'llm', name: '生成', config: { provider_ref: 'offline/model', extra_params: { seed: 0 }, max_retries: 3 }, inputs: { user_prompt: 'hello' }, outputs: [], is_answer: false })
function form(kind: 'task' | 'chat' = 'task', nodeType = 'llm') {
  const definition = createBlankWorkflow('fields', kind)
  return mount(defineComponent({ components: { LlmNodeForm }, setup: () => ({ config: ref(initial().config), definition, nodeType }), template: '<LlmNodeForm :node-type="nodeType" :config="config" :definition="definition" @update:config="config = $event" />' }), { global: { stubs } })
}
beforeEach(() => vi.clearAllMocks())
it('task选择structured并编辑业务字段，兄弟配置和未覆盖采样保持', async () => {
  const w = form(); await flushPromises()
  expect(w.get('[data-testid="llm-mode-output-preview"]').text()).toContain('result')
  await w.get('[data-testid="llm-output-mode"]').setValue('structured')
  expect(w.find('[data-testid="llm-business-schema"]').exists()).toBe(true)
  const add = w.findAll('button').find(button => button.text() === '添加字段')!
  await add.trigger('click'); await flushPromises()
  await w.get('[data-testid="field-business-new_field-key"]').setValue('summary')
  const config = w.getComponent(LlmNodeForm).props('config')
  expect(config).toMatchObject({ output_mode: 'structured', business_schema: [{ key: 'summary', type: 'str', required: true }], extra_params: { seed: 0 }, max_retries: 3 })
  expect(config).not.toHaveProperty('temperature')
  expect(config).not.toHaveProperty('max_tokens')
  expect(config).not.toHaveProperty('top_p')
})
it.each(['temperature', 'max_tokens', 'top_p'])('显式%s=0保留，清除删除键而不写null', async key => {
  const w = form(); await flushPromises()
  await w.get(`[data-testid="sampling-${key}"] input`).setValue('0')
  expect(w.getComponent(LlmNodeForm).props('config')[key]).toBe(0)
  await w.get(`[data-testid="clear-config-${key}"]`).trigger('click')
  expect(w.getComponent(LlmNodeForm).props('config')).not.toHaveProperty(key)
  expect(w.text()).toContain('资源默认')
})
it('chat和ReAct不显示结构化入口；环境路径说明SDK默认', async () => {
  expect(form('chat').find('[data-testid="llm-output-mode"]').exists()).toBe(false)
  expect(form('task', 'react').find('[data-testid="llm-output-mode"]').exists()).toBe(false)
  const w = mount(LlmNodeForm, { props: { config: {}, definition: createBlankWorkflow('env', 'task') }, global: { stubs } })
  await flushPromises()
  expect(w.text()).toContain('SDK 默认')
})
it('面板派生result子字段，元信息只读，切回text保留schema及已有下游ref', async () => {
  const definition = createBlankWorkflow('fields', 'task')
  const generate = initial()
  generate.config = { ...generate.config, output_mode: 'structured', business_schema: [{ key: 'summary', type: 'str', required: true, description: '摘要' }] }
  definition.nodes = [generate, { ...initial(), key: 'out', type: 'output', inputs: { summary: { ref: ['nodes', 'generate', 'outputs', 'result', 'summary'] } }, config: {} }]
  const w = mount(defineComponent({ components: { NodeConfigPanel }, setup: () => ({ node: ref(generate), definition }), template: '<NodeConfigPanel :node="node" :definition="definition" @update:node="node = {...node, ...$event}" />' }), { global: { stubs } })
  await flushPromises()
  expect(w.get('[data-testid="node-output-result.summary"]').text()).toContain('str')
  expect(w.get('[data-testid="node-output-model"]').text()).toContain('str')
  expect(w.find('[data-testid="field-model-type"]').exists()).toBe(false)
  expect(w.get('[data-testid="llm-mode-impact"]').text()).toContain('nodes/1/inputs/summary')
  await w.get('[data-testid="llm-output-mode"]').setValue('text'); await flushPromises()
  expect(w.find('[data-testid="node-output-result.summary"]').exists()).toBe(false)
  expect(w.get('[data-testid="node-output-response"]').text()).toContain('str')
  expect(w.getComponent(LlmNodeForm).props('config').business_schema).toEqual(generate.config.business_schema)
  expect(definition.nodes[1].inputs.summary).toEqual({ ref: ['nodes', 'generate', 'outputs', 'result', 'summary'] })
})
it('无效业务默认值草稿期间不能切换模式，兄弟编辑保留原文本', async () => {
  const w = form(); await flushPromises()
  await w.get('[data-testid="llm-output-mode"]').setValue('structured')
  await w.findAll('button').find(button => button.text() === '添加字段')!.trigger('click'); await flushPromises()
  await w.get('[data-testid="field-business-new_field-default"]').setValue('{bad')
  expect(w.get('[data-testid="llm-output-mode"]').attributes('disabled')).toBeDefined()
  await w.get('[data-testid="sampling-temperature"] input').setValue('0')
  expect((w.get('[data-testid="field-business-new_field-default"]').element as HTMLTextAreaElement).value).toBe('{bad')
  expect(w.getComponent(LlmNodeForm).emitted('draft-validity')!.at(-1)![0]).toBe(true)
})
it('只为此前合法的生成声明同步契约；手写冲突保持可定位', async () => {
  const definition = createBlankWorkflow('fields', 'task')
  const generate = initial()
  generate.outputs = [{ key: 'handwritten', type: 'str', required: true, default: null, description: '' }]
  const w = mount(NodeConfigPanel, { props: { node: generate, definition }, global: { stubs } })
  await flushPromises()
  await w.get('[data-testid="llm-output-mode"]').setValue('structured')
  const patch = w.emitted('update:node')!.at(-1)![0] as Partial<NodeV2DTO>
  expect(patch.config?.output_mode).toBe('structured')
  expect(patch.outputs).toBeUndefined()
  expect(generate.outputs[0].key).toBe('handwritten')
})

it('keeps an incomplete sampling number outside the document and commits zero to only its own field', async () => {
  const config = { provider_ref: 'offline/model', temperature: 0.7, extra_params: { seed: 3 } }
  const w = mount(LlmNodeForm, { props: { config, definition: createBlankWorkflow('sampling', 'task') }, global: { stubs } })
  await flushPromises()
  await w.get('[data-testid="sampling-temperature"] input').setValue('-')
  expect(w.emitted('update:config')).toBeUndefined()
  expect(w.emitted('draft-validity')?.at(-1)).toEqual([true])
  await w.get('[data-testid="sampling-temperature"] input').setValue('0')
  expect(w.emitted('update:config')?.at(-1)).toEqual([{ ...config, temperature: 0 }])
  expect(w.emitted('draft-validity')?.at(-1)).toEqual([false])
})
