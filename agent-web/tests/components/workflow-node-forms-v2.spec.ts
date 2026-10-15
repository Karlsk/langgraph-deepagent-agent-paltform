// @vitest-environment happy-dom
import { advancedValue, bindingField } from '../helpers/bindingEditor'
import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, ref } from 'vue'
import NodeConfigPanel from '@/views/workflow/panel/NodeConfigPanel.vue'
import { createBlankWorkflow, type NodeV2DTO } from '@/workflow/v2Model'
import { DEFAULT_CONFIGS, DEFAULT_INPUTS } from '../fixtures/node-descriptors'
import { DEFAULT_OUTPUTS } from '../fixtures/node-descriptors'
vi.mock('@/composables/useProviderModels', () => ({ useProviderModels: () => ({ groups: ref([]), byRef: ref(new Map()), byModelId: ref(new Map()), loading: ref(false), load: vi.fn() }) }))
const stubs = { ElForm: { template: '<div><slot /></div>' }, ElFormItem: { template: '<div><slot /></div>' }, ElSelect: true, ElOption: true, ElOptionGroup: true, ElInputNumber: true }
function panel(type: string, extra: Partial<NodeV2DTO> = {}) {
  const node: NodeV2DTO = { key: 'step', type, name: 'Step', inputs: {}, config: {}, outputs: [], is_answer: false, ...extra }
  return mount(defineComponent({ components: { NodeConfigPanel }, setup: () => ({ node: ref(node), definition: createBlankWorkflow('test', 'task') }), template: '<NodeConfigPanel :node="node" :definition="definition" @update:node="node = {...node, ...$event}" />' }), { global: { stubs } })
}
describe('v2 node forms', () => {
  it.each(['llm', 'react'])('%s writes prompt to inputs, preserves config, and edits Answer', async type => {
    const wrapper = panel(type, { config: { model_name: 'custom', extra_params: { seed: 4 } }, inputs: { user_prompt: 'before' } })
    await wrapper.get('[data-testid="inputs-user_prompt"]').setValue('hello ${input.query}')
    await wrapper.get('[data-testid="node-is-answer"]').setValue(true)
    const node = (wrapper.vm as unknown as { node: NodeV2DTO }).node
    expect(node.inputs.user_prompt).toBe('hello ${input.query}')
    expect(node.config).toEqual({ model_name: 'custom', extra_params: { seed: 4 } })
    expect(node.is_answer).toBe(true)
  })
  it('HTTP retains typed headers/body/ref in inputs and keeps transport config separate', async () => {
    const wrapper = panel('http', { config: { timeout: 5 }, inputs: { url: 'https://example.test' } })
    await advancedValue(wrapper, 'inputs-headers', '{"X-Token":{"ref":["secrets","token"]}}')
    await advancedValue(wrapper, 'inputs-body', '{"nested":[1,true,null]}')
    await wrapper.get('[data-testid="config-timeout"]').setValue('12')
    const node = (wrapper.vm as unknown as { node: NodeV2DTO }).node
    expect(node.config).toEqual({ timeout: 12 })
    expect(node.inputs).toEqual({ url: 'https://example.test', headers: { 'X-Token': { ref: ['secrets', 'token'] } }, body: { nested: [1, true, null] } })
    expect(wrapper.find('[data-testid="node-is-answer"]').exists()).toBe(false)
  })
  it('Python edits named inputs and code without dropping config and exposes declared outputs', async () => {
    const wrapper = panel('python', { config: { code: 'def main(x): return {"result": x}', sandboxed: true }, inputs: { x: 2 }, outputs: [{ key: 'result', type: 'int', required: true, default: null, description: '' }] })
    await advancedValue(wrapper, 'inputs-x', '{"ref":["input",""]}')
    await wrapper.get('[data-testid="config-code"]').setValue('def main(x): return {"result": x + 1}')
    expect(wrapper.get('[data-testid="node-outputs-title"]').text()).toBe('输出契约（字段声明，只读）')
    expect(wrapper.get('[data-testid="node-output-result"]').text()).toBe('result · int')
    expect(wrapper.find('[data-testid="field-python-output-result-type"]').exists()).toBe(true)
    const node = (wrapper.vm as unknown as { node: NodeV2DTO }).node
    expect(node.inputs.x).toEqual({ ref: ['input', ''] })
    expect(node.config.code).toBe('def main(x): return {"result": x + 1}')
    expect(node.config.sandboxed).toBe(true)
    expect(node.config).not.toHaveProperty('inputs')
    expect(node.outputs[0].type).toBe('int')
  })
  it('llm 无自定义 outputs 时只读展示类型默认契约（object 展平一层），不再渲染字段编辑器', async () => {
    const wrapper = panel('llm')
    expect(wrapper.get('[data-testid="node-outputs-title"]').text()).toBe('输出契约（固定契约，只读）')
    expect(wrapper.get('[data-testid="node-output-response"]').text()).toBe('response · str')
    expect(wrapper.get('[data-testid="node-output-tokens.total"]').text()).toBe('tokens.total · int')
    expect(wrapper.find('[data-testid^="field-node-output-"]').exists()).toBe(false)
    expect(wrapper.emitted('draft-validity')).toBeUndefined()
  })
  it('unknown plugins retain all inputs/config when editing display name', async () => {
    const wrapper = panel('custom_plugin', { config: { vendor: { nested: [1, false] } }, inputs: { raw: { ref: [1] } } })
    await wrapper.get('[data-testid="node-name"]').setValue('Renamed')
    const node = (wrapper.vm as unknown as { node: NodeV2DTO }).node
    expect(node.key).toBe('step')
    expect(node.name).toBe('Renamed')
    expect(node.config).toEqual({ vendor: { nested: [1, false] } })
    expect(node.inputs).toEqual({ raw: { ref: [1] } })
    expect(wrapper.text()).toContain('通用 JSON')
  })
  it('default six registered node configurations contain only v2 fields', () => {
    expect(DEFAULT_CONFIGS.http).toMatchObject({ timeout: 30, verify_ssl: false, mock_responses: null })
    expect(DEFAULT_CONFIGS.http).not.toHaveProperty('url')
    expect(DEFAULT_CONFIGS.llm).not.toHaveProperty('system_prompt')
    expect(DEFAULT_CONFIGS.python).toMatchObject({ sandboxed: false })
    expect(DEFAULT_CONFIGS.python).not.toHaveProperty('inputs')
    expect(DEFAULT_CONFIGS.subworkflow).toEqual({ workflow_id: '', version: null, inputs_mapping: {}, timeout: 600 })
    expect(DEFAULT_CONFIGS.loop).toMatchObject({ max_iterations: 100, max_concurrency: 5, parallel: false })
    expect(DEFAULT_CONFIGS.react).toMatchObject({ model_name: 'gpt-4o-mini', max_iterations: 10, mcp_servers: [] })
    expect(DEFAULT_INPUTS.http).toMatchObject({ method: 'POST' })
    expect(DEFAULT_INPUTS.react).toHaveProperty('tools')
    expect(DEFAULT_OUTPUTS.llm.map(field => field.key)).toEqual(['response', 'model', 'tokens'])
    expect(DEFAULT_OUTPUTS.http.map(field => field.type)).toEqual(['int', 'str', 'json'])
    expect(DEFAULT_OUTPUTS.python).toEqual([])
  })
})
it('inserts typed refs or appends templates to the selected port and retains sibling values', async () => {
  const wrapper = panel('http', { inputs: { url: 'https://example.test/', method: 'POST' } })
  await bindingField(wrapper, 'inputs-url').get('[data-testid="binding-mode"]').setValue('template')
  await bindingField(wrapper, 'inputs-url').get('[data-testid="variable-path"]').setValue('["sys","run_id"]')
  await wrapper.get('[data-testid="insert-template"]').trigger('click')
  let node = (wrapper.vm as unknown as { node: NodeV2DTO }).node
  expect(node.inputs).toEqual({ url: 'https://example.test/${sys.run_id}', method: 'POST' })
  await bindingField(wrapper, 'inputs-body').get('[data-testid="binding-mode"]').setValue('ref')
  await bindingField(wrapper, 'inputs-body').get('[data-testid="variable-path"]').setValue('["sys","run_id"]')
  await bindingField(wrapper, 'inputs-body').get('[data-testid="insert-ref"]').trigger('click')
  node = (wrapper.vm as unknown as { node: NodeV2DTO }).node
  expect(node.inputs.body).toEqual({ ref: ['sys', 'run_id'] })
  expect(node.inputs.method).toBe('POST')
})
it('React keeps tools in inputs and static MCP and iteration configuration in config', async () => {
  const wrapper = panel('react', { config: { model_name: 'custom' }, inputs: { user_prompt: 'query' } })
  await advancedValue(wrapper, 'inputs-tools', '["tool_a", "${config.tool}"]')
  await advancedValue(wrapper, 'config-mcp_servers', '["server"]')
  await wrapper.get('[data-testid="config-max_iterations"]').setValue('3')
  const node = (wrapper.vm as unknown as { node: NodeV2DTO }).node
  expect(node.inputs).toEqual({ user_prompt: 'query', tools: ['tool_a', '${config.tool}'] })
  expect(node.config).toEqual({ model_name: 'custom', mcp_servers: ['server'], max_iterations: 3 })
})
it('refuses template append after a literal dollar without silently turning the reference into escaped text', async () => {
  const wrapper = panel('http', { inputs: { url: 'cost: $' } })
  await bindingField(wrapper, 'inputs-url').get('[data-testid="binding-mode"]').setValue('template')
  await wrapper.get('[data-testid="variable-path"]').setValue('["sys","run_id"]')
  await wrapper.get('[data-testid="insert-template"]').trigger('click')
  expect((wrapper.vm as unknown as { node: NodeV2DTO }).node.inputs.url).toBe('cost: $')
  expect(wrapper.get('[data-testid="prompt-insert-error"]').text()).toContain('转义')
  await bindingField(wrapper, 'inputs-url').get('[data-testid="binding-mode"]').setValue('ref')
  await wrapper.get('[data-testid="variable-path"]').setValue('["sys","run_id"]')
  await wrapper.get('[data-testid="insert-ref"]').trigger('click')
  expect((wrapper.vm as unknown as { node: NodeV2DTO }).node.inputs.url).toEqual({ ref: ['sys', 'run_id'] })
  expect(wrapper.find('[data-testid="prompt-insert-error"]').exists()).toBe(false)
})

it('react_sections_preserve_each_other through edits and clearing owned fields', async () => {
  const wrapper = panel('react', { config: { model_name: 'custom', max_iterations: 9, mcp_servers: ['old'], base_url: 'https://test', extra_params: { seed: 4 }, future: { x: true } }, inputs: { user_prompt: 'query' } })
  await wrapper.get('[data-testid="config-max_iterations"]').setValue('3')
  let node = (wrapper.vm as unknown as { node: NodeV2DTO }).node
  expect(node.config).toMatchObject({ base_url: 'https://test', extra_params: { seed: 4 }, future: { x: true } })
  await advancedValue(wrapper, 'config-extra_params', '{"seed":7}')
  await wrapper.get('[data-testid="config-base_url"]').setValue('')
  node = (wrapper.vm as unknown as { node: NodeV2DTO }).node
  expect(node.config).toMatchObject({ max_iterations: 3, mcp_servers: ['old'], future: { x: true }, extra_params: { seed: 7 } })
  expect(node.inputs.user_prompt).toBe('query')
})

it('parent mounted validity does not overwrite first child invalid', async () => {
  const invalidChild = defineComponent({ emits: ['draft-validity'], mounted() { this.$emit('draft-validity', true) }, template: '<div />' })
  const wrapper = mount(NodeConfigPanel, { props: { node: { key: 'a', type: 'llm', name: 'A', config: {}, inputs: {}, outputs: [], is_answer: false } }, global: { stubs: { ...stubs, LlmNodeForm: invalidChild } } })
  expect(wrapper.emitted('draft-validity')?.at(-1)?.[0]).toBe(true)
  wrapper.unmount()
})

it.each([['llm', '固定契约'], ['python', '字段声明'], ['subworkflow', '所钉子流'], ['http', '响应声明']])('shows the authoritative %s output source without changing the document', (type, label) => {
  const wrapper = panel(type, { config: { workflow_id: '', version: 3 }, outputs: [] })
  expect(wrapper.get('[data-testid="node-outputs-title"]').text()).toContain(label)
  expect((wrapper.vm as unknown as { node: NodeV2DTO }).node.config).toEqual({ workflow_id: '', version: 3 })
})
