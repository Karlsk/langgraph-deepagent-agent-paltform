// @vitest-environment happy-dom
import { advancedValue } from '../helpers/bindingEditor'
import { expect, it, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import SubWorkflowNodeForm from '@/views/workflow/panel/SubWorkflowNodeForm.vue'
const api = vi.hoisted(() => ({ listWorkflows: vi.fn(), listWorkflowVersions: vi.fn() }))
vi.mock('@/api/workflow', () => api)
const config = { workflow_id: 'child', version: 7, inputs_mapping: { x: { ref: ['input', 'x'] } }, timeout: 600, extra: { retained: true } }
beforeEach(() => { api.listWorkflows.mockResolvedValue([{ workflow_id: 'child', kind: 'task' }]); api.listWorkflowVersions.mockResolvedValue({ items: [], total: 0 }) })
it('retains unavailable target and pin after network failure and retains advanced fields', async () => {
  api.listWorkflows.mockRejectedValueOnce(new Error('offline'))
  api.listWorkflowVersions.mockRejectedValueOnce(new Error('offline'))
  const w = mount(SubWorkflowNodeForm, { props: { config } })
  await flushPromises()
  expect(w.text()).toContain('加载失败')
  expect(w.text()).toContain('child')
  expect(w.text()).toContain('v7')
  await w.get('[data-testid="config-timeout"]').setValue('30')
  expect(w.emitted('update:config')?.[0][0]).toEqual({ ...config, timeout: 30 })
})
it('retains invalid mapping draft and signals invalidity without updating config', async () => {
  const w = mount(SubWorkflowNodeForm, { props: { config } })
  await flushPromises()
  await advancedValue(w, 'config-inputs_mapping', '{bad')
  expect(w.emitted('update:config')).toBeUndefined()
  expect(w.emitted('draft-validity')?.at(-1)).toEqual([true])
})
it('read-only disables editing and external config changes refresh values', async () => {
  const w = mount(SubWorkflowNodeForm, { props: { config, readonly: true } })
  await flushPromises()
  expect(w.get('fieldset').attributes('disabled')).toBeDefined()
  await w.setProps({ config: { ...config, timeout: 12 } })
  expect((w.get('[data-testid="config-timeout"]').element as HTMLTextAreaElement).value).toBe('12')
})
it('loads further immutable pages and ignores stale results when target changes', async () => {
  api.listWorkflowVersions.mockResolvedValueOnce({ items: [{ version: 7, kind: 'task', status: 'draft' }], total: 2 })
  const w = mount(SubWorkflowNodeForm, { props: { config } })
  await flushPromises()
  api.listWorkflowVersions.mockResolvedValueOnce({ items: [{ version: 6, kind: 'task', status: 'published' }], total: 2 })
  await w.findAll('button').find(b => b.text() === '更多版本')!.trigger('click')
  await flushPromises()
  expect(w.get('[data-testid="subworkflow-version"]').text()).toContain('v6')
  let resolve!: (value: unknown) => void
  api.listWorkflowVersions.mockImplementationOnce(() => new Promise(r => { resolve = r }))
  await w.setProps({ config: { ...config, workflow_id: 'slow' } })
  api.listWorkflowVersions.mockResolvedValueOnce({ items: [{ version: 9, kind: 'task', status: 'draft' }], total: 1 })
  await w.setProps({ config: { ...config, workflow_id: 'fast', version: 9 } })
  await flushPromises()
  resolve({ items: [{ version: 3, kind: 'task', status: 'draft' }], total: 1 })
  await flushPromises()
  expect(w.get('[data-testid="subworkflow-version"]').text()).toContain('v9')
  expect(w.get('[data-testid="subworkflow-version"]').text()).not.toContain('v3')
})
