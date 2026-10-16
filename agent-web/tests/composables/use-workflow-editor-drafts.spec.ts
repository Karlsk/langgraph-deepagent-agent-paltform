// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { computed, defineComponent, h, nextTick, ref } from 'vue'
import { useWorkflowEditorDrafts } from '@/composables/useWorkflowEditorDrafts'
import { WORKFLOW_FIELD_DRAFTS } from '@/workflow/fieldDrafts'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import { useWorkflowDesignerV2 } from '@/composables/useWorkflowDesignerV2'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), getWorkflowCatalog: vi.fn(), saveWorkflow: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('@/utils/notify', () => ({ notifySuccess: vi.fn() }))
function deferred<T>() { let resolve!: (value: T) => void; const promise = new Promise<T>(done => { resolve = done }); return { promise, resolve } }
beforeEach(() => { vi.resetAllMocks(); api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow)) })

describe('editor request ownership', () => {
  it('does not install a refresh response over a later edit', async () => {
    const state = useWorkflowDesignerV2(); await state.load('rich')
    const request = deferred<unknown>(); api.getWorkflow.mockReturnValueOnce(request.promise)
    const loading = state.load('rich')
    state.updateDefinition({ ...state.definition.value!, name: 'Edit during refresh' })
    request.resolve({ ...cloneWorkflow(richWorkflow), name: 'Late server value' }); await loading
    expect(state.definition.value?.name).toBe('Edit during refresh')
    expect(state.isDirty.value).toBe(true)
    expect(state.isLoading.value).toBe(false)
  })
  it('a previous context preview finally cannot unlock or replace a new preview', async () => {
    const state = useWorkflowDesignerV2(); await state.load('rich')
    const old = deferred<unknown>(); const fresh = deferred<unknown>()
    api.validateWorkflow.mockReturnValueOnce(old.promise).mockReturnValueOnce(fresh.promise)
    const first = state.preflight()
    state.startNew({ workflowId: 'next' })
    const second = state.preflight()
    expect(state.isValidating.value).toBe(true)
    old.resolve({ definition: richWorkflow, catalog: { input: ['old'] }, warnings: [] }); await first
    expect(state.isValidating.value).toBe(true)
    expect(state.catalog.value).toBeNull()
    fresh.resolve({ definition: state.definition.value, catalog: { sys: [], input: [], config: [], state: [], nodes: {} }, warnings: [] }); await second
    expect(state.isValidating.value).toBe(false)
    expect(state.previewDefinition.value?.workflow_id).toBe('next')
  })
  it('keeps saved clean baseline after a failed save of an unchanged document', async () => {
    const state = useWorkflowDesignerV2(); await state.load('rich')
    api.validateWorkflow.mockRejectedValueOnce(new Error('offline'))
    expect(await state.save()).toBe(false)
    expect(state.isDirty.value).toBe(false)
  })
})

describe('draft registration ownership', () => {
  it('disposes only its active registration while retained raw drafts remain repairable', () => {
    const drafts = createWorkflowFieldDrafts()
    const a = { nodeKey: 'a', fieldPath: ['inputs', 'value'] }
    const b = { nodeKey: 'b', fieldPath: ['config', 'code'] }
    const old = drafts.register(a)
    old.setError('old mount error')
    const current = drafts.register(a)
    current.setError('new mount error')
    const other = drafts.register(b); other.setError('other error')
    old.setError(null); old.dispose()
    expect(drafts.blockingReasons.value.map(x => x.error)).toEqual(['new mount error', 'other error'])
    drafts.write(a, { raw: '{unfinished', mode: 'json', error: 'invalid JSON' })
    current.dispose()
    expect(drafts.read(a)?.raw).toBe('{unfinished')
    expect(drafts.blockingReasons.value.map(x => x.error)).toEqual(['invalid JSON', 'other error'])
    drafts.clear(a)
    expect(drafts.blockingReasons.value.map(x => x.error)).toEqual(['other error'])
    other.dispose()
    expect(drafts.blockingReasons.value).toEqual([])
  })
})

it('keeps mounted registration across content updates of the same owner, then disposes on unmount', async () => {
  const drafts = createWorkflowFieldDrafts()
  const node = ref({ key: 'same', name: 'Initial' })
  const Harness = defineComponent({ setup() {
    const registration = useWorkflowEditorDrafts(computed(() => ({ nodeKey: node.value.key, fieldPath: ['$panel'] })))
    registration.setError('unfinished configuration')
    return () => h('span', node.value.name)
  } })
  const wrapper = mount(Harness, { global: { provide: { [WORKFLOW_FIELD_DRAFTS as symbol]: drafts } } })
  node.value = { key: 'same', name: 'Renamed' }; await nextTick()
  expect(wrapper.text()).toBe('Renamed')
  expect(drafts.blockingReasons.value.map(x => x.error)).toEqual(['unfinished configuration'])
  wrapper.unmount()
  expect(drafts.blockingReasons.value).toEqual([])
})
