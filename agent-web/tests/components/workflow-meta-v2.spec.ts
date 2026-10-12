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

  it('kindLocked=true 时类型只读并提示不可修改', () => {
    const wrapper = mountPanel()
    expect(wrapper.find('[data-testid="meta-kind"]').attributes('disabled')).toBeUndefined()
    const locked = mount(WorkflowMetaPanelV2, { props: { definition: createBlankWorkflow('flow', 'task'), issues: [], kindLocked: true } })
    expect(locked.find('[data-testid="meta-kind"]').attributes('disabled')).toBeDefined()
    expect(locked.text()).toContain('首次保存后类型不可修改')
  })
})
