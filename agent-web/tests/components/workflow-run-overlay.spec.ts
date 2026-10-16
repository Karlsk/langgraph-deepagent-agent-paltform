// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { describe, it, expect, vi } from 'vitest'
import WorkflowRunOverlay from '@/views/workflow/canvas/WorkflowRunOverlay.vue'
const api = vi.hoisted(() => ({ getWorkflowRunTree: vi.fn(), getWorkflowRun: vi.fn() }))
vi.mock('@/api/workflow', () => api)

describe('completed audit canvas overlay', () => {
  it('keeps parallel iterations and child executions distinct and locates the root caller', async () => {
    api.getWorkflowRunTree.mockResolvedValue([
      { run_id: 'root', workflow_id: 'flow', parent_run_id: null, parent_node_key: null },
      { run_id: 'child', workflow_id: 'nested', parent_run_id: 'root', parent_node_key: 'call' },
    ])
    api.getWorkflowRun.mockImplementation((_id, run) => Promise.resolve({ nodes: run === 'root' ? [
      { id: 11, run_id: 'root', node_key: 'call', status: 'success', iteration_index: 0, sub_run_id: 'child' },
      { id: 12, run_id: 'root', node_key: 'call', status: 'success', iteration_index: 1, sub_run_id: null },
    ] : [{ id: 13, run_id: 'child', node_key: 'emit', status: 'success', iteration_index: null, sub_run_id: null }] }))
    const wrapper = mount(WorkflowRunOverlay, { props: { workflowId: 'flow', runId: 'root' } })
    await wrapper.get('[data-testid="load-overlay"]').trigger('click')
    await flushPromises()
    const rows = wrapper.findAll('[data-testid="audit-instance"]')
    expect(rows).toHaveLength(3)
    expect(rows.map(row => row.attributes('data-instance-id'))).toEqual(['root:11', 'root:12', 'child:13'])
    expect(rows[0].text()).toContain('轮次 0')
    expect(rows[1].text()).toContain('轮次 1')
    expect(rows[2].text()).toContain('root / call')
    await rows[2].trigger('click')
    expect(wrapper.emitted('select-node')).toEqual([['call']])
    await wrapper.setProps({ runId: 'next' })
    expect(wrapper.findAll('[data-testid="audit-instance"]')).toHaveLength(0)
  })
  it('shows read failure without pretending that no executions occurred', async () => {
    api.getWorkflowRunTree.mockRejectedValue(new Error('private'))
    const wrapper = mount(WorkflowRunOverlay, { props: { workflowId: 'flow', runId: 'root' } })
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('无法读取')
    expect(wrapper.text()).not.toContain('private')
  })
})

it('ignores stale completed reads after switching runs', async () => {
  let resolve!: (value: unknown) => void
  api.getWorkflowRunTree.mockImplementationOnce(() => new Promise(done => { resolve = done }))
  const wrapper = mount(WorkflowRunOverlay, { props: { workflowId: 'flow', runId: 'old' } })
  await wrapper.get('button').trigger('click')
  await wrapper.setProps({ runId: 'new' })
  resolve([])
  await flushPromises()
  expect(wrapper.findAll('[data-testid="audit-instance"]')).toHaveLength(0)
  expect(wrapper.text()).toContain('new')
})
it('shows the persisted root version instead of the current editor/live version', async () => {
  api.getWorkflowRunTree.mockResolvedValue([{ run_id: 'past', workflow_id: 'flow', workflow_version: 7, status: 'success', parent_run_id: null, parent_node_key: null }])
  api.getWorkflowRun.mockResolvedValue({ nodes: [] })
  const w = mount(WorkflowRunOverlay, { props: { workflowId: 'flow', runId: 'past', liveVersion: 99 } })
  await w.get('[data-testid="load-overlay"]').trigger('click'); await flushPromises()
  expect(w.text()).toContain('v7')
  expect(w.text()).not.toContain('v99')
  w.unmount()
})
it('never delivers an old audit read after the overlay unmounts', async () => {
  let release!: (value: unknown) => void
  api.getWorkflowRunTree.mockReturnValueOnce(new Promise(resolve => { release = resolve }))
  const w = mount(WorkflowRunOverlay, { props: { workflowId: 'flow', runId: 'past' } })
  await w.get('[data-testid="load-overlay"]').trigger('click')
  w.unmount()
  release([]); await flushPromises()
  expect(w.emitted('loaded')).toBeUndefined()
})
