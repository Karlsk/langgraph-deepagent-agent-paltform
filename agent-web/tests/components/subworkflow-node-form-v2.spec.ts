// @vitest-environment happy-dom
import { advancedValue } from '../helpers/bindingEditor'
import { expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, ref } from 'vue'
import SubWorkflowNodeForm from '@/views/workflow/panel/SubWorkflowNodeForm.vue'
vi.mock('@/api/workflow', () => ({ listWorkflows: vi.fn().mockResolvedValue([{ workflow_id: 'self', kind: 'task' }, { workflow_id: 'child', kind: 'task' }, { workflow_id: 'chat', kind: 'chat' }]), listWorkflowVersions: vi.fn().mockResolvedValue({ items: [{ version: 4, kind: 'task', status: 'draft' }, { version: 3, kind: 'chat', status: 'published' }], total: 2, page: 1, pageSize: 20 }) }))
it('selects an existing task and immutable task version without old config keys', async () => {
  const wrapper = mount(defineComponent({ components: { SubWorkflowNodeForm }, setup: () => ({ config: ref({ workflow_id: '', version: null, inputs_mapping: {}, timeout: 600 }) }), template: '<SubWorkflowNodeForm :config="config" exclude-workflow-id="self" @update:config="config = $event" />' }))
  await flushPromises()
  expect(wrapper.get('[data-testid="subworkflow-target"]').text()).not.toContain('chat')
  await wrapper.get('[data-testid="subworkflow-target"]').setValue('child')
  await flushPromises()
  expect(wrapper.get('[data-testid="subworkflow-version"]').text()).not.toContain('v3')
  expect(wrapper.text()).toContain('自动钉选')
  await wrapper.get('[data-testid="subworkflow-version"]').setValue('4')
  await advancedValue(wrapper, 'config-inputs_mapping', '{"query":{"ref":["input","query"]}}')
  await wrapper.get('[data-testid="config-timeout"]').setValue('45')
  expect((wrapper.vm as unknown as { config: unknown }).config).toEqual({ workflow_id: 'child', version: 4, inputs_mapping: { query: { ref: ['input', 'query'] } }, timeout: 45 })
})
