// @vitest-environment happy-dom
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import WorkflowMetaPanelV2 from '@/views/workflow/panel/WorkflowMetaPanelV2.vue'
import { createBlankWorkflow, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

function mountPanel() {
  const definition = createBlankWorkflow('flow', 'task')
  definition.inputs = [{ key: 'prompt', type: 'str', required: true, default: null, description: '' }]
  return mount(WorkflowMetaPanelV2, { props: { definition, issues: [] } })
}

describe('WorkflowMetaPanelV2', () => {
  it('switches kind without clearing task fields and shows server fields readonly', async () => {
    const wrapper = mountPanel()
    await wrapper.find('[data-testid="meta-kind"]').setValue('chat')
    const patch = wrapper.emitted('patch')!.at(-1)![0] as Partial<WorkflowDefinitionV2DTO>
    expect(patch).toEqual({ kind: 'chat' })
    expect(wrapper.text()).toContain('draft')
    expect(wrapper.find('[data-testid="meta-version"]').element.tagName).not.toBe('INPUT')
  })

  it('emits typed config, state and cycle patches', async () => {
    const wrapper = mountPanel()
    await wrapper.find('[data-testid="meta-config"]').setValue('{"limit": 2}')
    expect(wrapper.emitted('patch')!.at(-1)![0]).toEqual({ config: { limit: 2 } })
    await wrapper.find('[data-testid="meta-state"]').setValue('{"items":{"type":"list","default":[],"reducer":"add"}}')
    expect(wrapper.emitted('patch')!.at(-1)![0]).toEqual({ state: { items: { type: 'list', default: [], reducer: 'add' } } })
    await wrapper.find('[data-testid="meta-max-cycles"]').setValue('12')
    expect(wrapper.emitted('patch')!.at(-1)![0]).toEqual({ max_cycles: 12 })
  })

  it('edits memory and Answer contract while showing backend issues', async () => {
    const definition = createBlankWorkflow('chat', 'chat')
    const wrapper = mount(WorkflowMetaPanelV2, { props: { definition, issues: [{ field: 'outputs/0/key', message: 'answer required' }] } })
    await wrapper.find('[data-testid="meta-memory-enabled"]').setValue(true)
    expect(wrapper.emitted('patch')!.at(-1)![0]).toMatchObject({ features: { memory: { enabled: true } } })
    await wrapper.find('[data-testid="meta-add-answer"]').trigger('click')
    expect(wrapper.emitted('patch')!.at(-1)![0]).toEqual({ outputs: [{ key: 'answer', type: 'str', required: true, default: null, description: '' }] })
    expect(wrapper.text()).toContain('answer required')
    expect(wrapper.text()).toContain('answer')
  })

  it('only emits env or provider secret references', async () => {
    const wrapper = mountPanel()
    await wrapper.find('[data-testid="meta-secret-name"]').setValue('token')
    await wrapper.find('[data-testid="meta-secret-ref"]').setValue('API_TOKEN')
    await wrapper.find('[data-testid="meta-secret-add"]').trigger('click')
    expect(wrapper.emitted('patch')!.at(-1)![0]).toEqual({ secrets: { token: { env: 'API_TOKEN' } } })
    expect(wrapper.html()).not.toContain('plaintext')
  })

  it('emits a provider reference without a plaintext field', async () => {
    const wrapper = mountPanel()
    await wrapper.find('[data-testid="meta-secret-name"]').setValue('token')
    await wrapper.find('[data-testid="meta-secret-source"]').setValue('provider')
    await wrapper.find('[data-testid="meta-secret-ref"]').setValue('vault/token')
    await wrapper.find('[data-testid="meta-secret-add"]').trigger('click')
    expect(wrapper.emitted('patch')!.at(-1)![0]).toEqual({ secrets: { token: { provider: 'vault/token' } } })
    expect(wrapper.find('[data-testid="meta-secret-value"]').exists()).toBe(false)
  })

  it('does not silently discard a malformed secret while adding another reference', async () => {
    const definition = createBlankWorkflow('flow', 'task')
    definition.secrets = { broken: null } as unknown as WorkflowDefinitionV2DTO['secrets']
    const wrapper = mount(WorkflowMetaPanelV2, { props: { definition, issues: [] } })
    await wrapper.find('[data-testid="meta-secret-name"]').setValue('token')
    await wrapper.find('[data-testid="meta-secret-ref"]').setValue('API_TOKEN')
    await wrapper.find('[data-testid="meta-secret-add"]').trigger('click')
    expect(wrapper.emitted('patch')).toBeUndefined()
    expect(wrapper.text()).toContain('无效引用')
  })
})
