// @vitest-environment happy-dom
import { beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import NodeConfigPanel from '@/views/workflow/panel/NodeConfigPanel.vue'
import { createBlankWorkflow, type NodeV2DTO } from '@/workflow/v2Model'
import SubWorkflowNodeForm from '@/views/workflow/panel/SubWorkflowNodeForm.vue'

const api = vi.hoisted(() => ({ listWorkflows: vi.fn(), listWorkflowVersions: vi.fn(), getWorkflowVersionContract: vi.fn() }))
vi.mock('@/api/workflow', () => api)
const body = (version: number, id = 'child') => ({ workflow_id: id, version, schema_version: '2', kind: 'task', status: 'draft', body_hash: String(version).repeat(64), descriptor_revision: 'a'.repeat(64), inputs: version === 1 ? [{ key: 'query', type: 'str', required: true, description: 'question' }] : [{ key: 'count', type: 'int', required: true, description: 'count' }, { key: 'optional', type: 'bool', required: false, default: false, description: 'optional flag' }], outputs: [{ key: 'result', type: 'str', required: true, description: '' }] })
beforeEach(() => {
  vi.clearAllMocks()
  api.listWorkflows.mockResolvedValue([{ workflow_id: 'child', kind: 'task' }, { workflow_id: 'B', kind: 'task' }])
  api.listWorkflowVersions.mockImplementation(async (_id, _page, size) => ({ items: (size === 1 ? [2] : [2, 1]).map(version => ({ version, kind: 'task', status: 'draft' })), total: 2, page: 1, pageSize: size }))
  api.getWorkflowVersionContract.mockImplementation(async (id, version) => body(version, id))
})
function form(config: Record<string, unknown>) {
  return mount(defineComponent({ components: { SubWorkflowNodeForm }, setup: () => ({ config: ref(config) }), template: '<SubWorkflowNodeForm :config="config" @update:config="config = $event" />' }))
}
it('initial automatic target shows required/optional/default rows without preflight or injecting defaults', async () => {
  const w = form({ workflow_id: 'child', version: null, inputs_mapping: {}, timeout: 600, future: { keep: true } })
  await flushPromises()
  expect(api.listWorkflowVersions).toHaveBeenCalledWith('child', 1, 1)
  expect(w.get('[data-testid="subworkflow-contract-source"]').text()).toContain('v2')
  expect(w.get('[data-testid="subworkflow-field-count"]').text()).toContain('必填')
  expect(w.get('[data-testid="subworkflow-field-optional"]').text()).toContain('false')
  expect(w.getComponent(SubWorkflowNodeForm).props('config').inputs_mapping).toEqual({})
  await w.get('[data-testid="mapping-count"]').setValue('0')
  expect(w.getComponent(SubWorkflowNodeForm).props('config')).toEqual({ workflow_id: 'child', version: null, inputs_mapping: { count: 0 }, timeout: 600, future: { keep: true } })
})
it('explicit versions show their exact fields and preserve changed/extra bindings with visible issues', async () => {
  const w = form({ workflow_id: 'child', version: 1, inputs_mapping: { query: 'kept' }, timeout: 600 })
  await flushPromises()
  expect(w.get('[data-testid="mapping-query"]').element.tagName).toBe('TEXTAREA')
  await w.get('[data-testid="subworkflow-version"]').setValue('2')
  await flushPromises()
  expect(w.get('[data-testid="subworkflow-field-count"]').text()).toContain('必填')
  expect(w.get('[data-testid="subworkflow-mapping-issues"]').text()).toContain('query')
  expect(w.getComponent(SubWorkflowNodeForm).props('config').inputs_mapping).toEqual({ query: 'kept' })
  expect(w.text()).toContain('result')
})
it('refreshes preview and failed-save contract facts without applying their version to the draft', async () => {
  const config = { workflow_id: 'child', version: null, inputs_mapping: { count: 0 }, timeout: 600 }
  const w = mount(SubWorkflowNodeForm, { props: { config } })
  await flushPromises()
  await w.setProps({ previewConfig: { workflow_id: 'child', version: 1 } })
  await flushPromises()
  expect(w.get('[data-testid="subworkflow-contract-source"]').text()).toContain('v1')
  expect(w.props('config').version).toBeNull()
  await w.setProps({ previewConfig: undefined, refreshRevision: 1 })
  await flushPromises()
  expect(w.get('[data-testid="subworkflow-contract-source"]').text()).toContain('v2')
  expect(w.props('config').inputs_mapping).toEqual({ count: 0 })
})
it('does not let a late A result replace B fields and retains unknown values when B fails', async () => {
  let resolve!: (value: unknown) => void
  api.getWorkflowVersionContract.mockImplementationOnce(() => new Promise(done => { resolve = done }))
  const w = form({ workflow_id: 'child', version: 1, inputs_mapping: { query: 'kept' } })
  await flushPromises()
  await w.get('[data-testid="subworkflow-target"]').setValue('B')
  await flushPromises()
  resolve(body(1)); await flushPromises()
  expect(w.get('[data-testid="subworkflow-contract-source"]').text()).toContain('B')
  expect(w.find('[data-testid="subworkflow-field-query"]').exists()).toBe(false)
  expect(w.getComponent(SubWorkflowNodeForm).props('config').inputs_mapping).toEqual({ query: 'kept' })
})

it('upgrades an explicit pin only after the action succeeds and preserves its mappings on failure', async () => {
  const w = form({ workflow_id: 'child', version: 1, inputs_mapping: { query: 'kept' } })
  await flushPromises()
  expect(w.getComponent(SubWorkflowNodeForm).props('config').version).toBe(1)
  api.listWorkflowVersions.mockRejectedValueOnce(new Error('unavailable'))
  await w.get('[data-testid="subworkflow-upgrade"]').trigger('click')
  await flushPromises()
  expect(w.getComponent(SubWorkflowNodeForm).props('config').version).toBe(1)
  await w.get('[data-testid="subworkflow-upgrade"]').trigger('click')
  await flushPromises()
  expect(w.getComponent(SubWorkflowNodeForm).props('config')).toMatchObject({ version: 2, inputs_mapping: { query: 'kept' } })
})
it('keeps a newly started parameter draft visible if the next version removes its declaration', async () => {
  const w = form({ workflow_id: 'child', version: 2, inputs_mapping: {} })
  await flushPromises()
  await w.get('[data-testid="mapping-count"]').setValue('-')
  await w.get('[data-testid="subworkflow-version"]').setValue('1')
  await flushPromises()
  expect((w.get('[data-testid="mapping-count"]').element as HTMLInputElement).value).toBe('-')
  expect(w.get('[data-testid="subworkflow-extra-count"]').text()).toContain('原值保留')
  expect(w.getComponent(SubWorkflowNodeForm).props('config').inputs_mapping).toEqual({})
})

it('retries a failed workflow directory without resetting the selected pin or mappings', async () => {
  api.listWorkflows.mockRejectedValueOnce(new Error('directory unavailable'))
  const w = form({ workflow_id: 'child', version: 1, inputs_mapping: { query: 'kept' } })
  await flushPromises()
  await w.get('[data-testid="subworkflow-retry-directory"]').trigger('click')
  await flushPromises()
  expect(w.get('[data-testid="subworkflow-target"]').text()).toContain('B')
  expect(w.getComponent(SubWorkflowNodeForm).props('config')).toEqual({ workflow_id: 'child', version: 1, inputs_mapping: { query: 'kept' } })
})

it('labels retained document outputs separately from the exact fetched contract without installing them', async () => {
  const node: NodeV2DTO = { key: 'child-node', type: 'subworkflow', name: 'Child', inputs: {}, config: { workflow_id: 'child', version: 2, inputs_mapping: {} }, outputs: [{ key: 'previous', type: 'str', required: true, description: '' }], is_answer: false }
  const definition = createBlankWorkflow('parent', 'task')
  definition.nodes = [node]
  const w = mount(NodeConfigPanel, { props: { node, definition } })
  await flushPromises()
  expect(w.get('[data-testid="node-outputs-title"]').text()).toContain('文档内输出声明')
  expect(w.get('[data-testid="node-outputs-title"]').text()).toContain('保存后同步')
  expect(w.getComponent(SubWorkflowNodeForm).text()).toContain('result')
  expect(node.outputs[0].key).toBe('previous')
  expect(w.emitted('update:node')).toBeUndefined()
})
