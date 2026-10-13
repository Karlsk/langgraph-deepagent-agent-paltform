// @vitest-environment happy-dom
import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { ref } from 'vue'
import NodeConfigPanel from '@/views/workflow/panel/NodeConfigPanel.vue'
import type { NodeV2DTO } from '@/workflow/v2Model'
vi.mock('@/composables/useProviderModels', () => ({ useProviderModels: () => ({ groups: ref([]), byRef: ref(new Map()), byModelId: ref(new Map()), loading: ref(false), load: vi.fn() }) }))
vi.mock('@/api/workflow', () => ({ listWorkflows: vi.fn().mockResolvedValue([]), listWorkflowVersions: vi.fn().mockResolvedValue({ items: [], total: 0 }) }))
const stubs = { ElForm: { template: '<div><slot /></div>' }, ElFormItem: { template: '<div><slot /></div>' }, ElSelect: true, ElOption: true, ElOptionGroup: true, ElInputNumber: true }
const node = (type = 'http'): NodeV2DTO => ({ key: 'step', type, name: 'Display', inputs: { url: 'https://example.test' }, config: { timeout: 12 }, outputs: [], is_answer: false })
function panel(value: NodeV2DTO | null, readonly = false) { return mount(NodeConfigPanel, { props: { node: value, readonly }, global: { stubs } }) }
describe('v2 node panel', () => {
  it('renders the empty state', () => { expect(panel(null).text()).toContain('请选择') })
  it.each(['llm', 'http', 'python', 'react', 'subworkflow', 'loop'])('selects %s form', type => { expect(panel(node(type)).find(`.${type}-node-form`).exists()).toBe(true) })
  it.each(['custom'])('keeps %s on JSON fallback until its dedicated form is provided', type => { expect(panel(node(type)).text()).toContain('通用 JSON') })
  it('emits isolated input patches and leaves transport config unchanged', async () => {
    const value = node()
    const wrapper = panel(value)
    await wrapper.get('[data-testid="inputs-url"]').setValue('https://new.example.test')
    expect(wrapper.emitted('update:node')?.[0]).toEqual([{ inputs: { url: 'https://new.example.test' } }])
    expect(value.inputs.url).toBe('https://example.test')
    expect(value.config).toEqual({ timeout: 12 })
  })
  it('edits name and deletes by stable key while the key input stays read-only', async () => {
    const wrapper = panel(node())
    await wrapper.get('[data-testid="node-name"]').setValue('New label')
    const keyInput = wrapper.get('[data-testid="node-key"]')
    expect(keyInput.attributes('readonly')).toBeDefined()
    await wrapper.get('.node-config-panel__delete-btn').trigger('click')
    expect(wrapper.emitted('update:node')).toEqual([[{ name: 'New label' }]])
    expect(wrapper.emitted('remove-node')?.[0]).toEqual(['step'])
  })
  it('disables readonly controls and suppresses mutating events', async () => {
    const wrapper = panel(node(), true)
    expect(wrapper.get('[data-testid="node-name"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('.node-config-panel__delete-btn').exists()).toBe(false)
    await wrapper.get('[data-testid="inputs-url"]').setValue('changed')
    expect(wrapper.emitted('update:node')).toBeUndefined()
  })
})
