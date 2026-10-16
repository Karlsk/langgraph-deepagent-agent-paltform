// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, h, shallowRef, type Ref } from 'vue'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter, RouterView, useRoute } from 'vue-router'
import { provideWorkflowAppIdentity, useWorkflowIdentitySource, type WorkflowAppIdentity } from '@/composables/useWorkflowAppIdentity'
const api = vi.hoisted(() => ({ listWorkflows: vi.fn() }))
vi.mock('@/api/workflow', () => api)
enableAutoUnmount(afterEach)
const source = shallowRef<WorkflowAppIdentity | null>(null)
const identity = (id: string, name = id, version = 7): WorkflowAppIdentity => ({ workflowId: id, name, kind: 'task', status: 'draft', version })
function deferred<T>() { let resolve!: (v: T) => void; let reject!: (e: unknown) => void; const promise = new Promise<T>((a,b) => { resolve=a;reject=b }); return { promise, resolve, reject } }
function rows(id: string, name = id, version = 7) { return [{ workflow_id: id, name, kind: 'task', status: 'draft', version, node_count: 1, entry_point: 'done' }] }
async function renderAt(path: string) {
  const Publisher = defineComponent({ setup() { useWorkflowIdentitySource(source); return () => h('p', 'document') } })
  const AnotherPublisher = defineComponent({ setup() { useWorkflowIdentitySource(source); return () => h('p', 'api document') } })
  const empty = { template: '<p>read only</p>' }
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/workflow/new/design', name: 'workflow-new-design', component: Publisher, meta: { layout: 'workflow', workflowSection: 'design' } },
    ...(['design','api','logs','monitoring'] as const).map(section => ({ path: '/workflow/:workflowId/'+section, name: 'workflow-'+section, component: section==='design' ? Publisher : section==='api' ? AnotherPublisher : empty, meta: { layout: 'workflow', workflowSection: section } })),
    { path: '/login', name: 'login', component: empty, meta: { hideShell: true } },
  ] })
  await router.push(path)
  let state!: Readonly<Ref<WorkflowAppIdentity>>
  const Root = defineComponent({ setup() { state=provideWorkflowAppIdentity(useRoute()).identity; return () => h('main',[h('output', JSON.stringify(state.value)), h(RouterView)]) } })
  const wrapper=mount(Root,{global:{plugins:[router]}});await flushPromises()
  return {wrapper,router,state}
}
beforeEach(()=>{vi.clearAllMocks();source.value=null;api.listWorkflows.mockResolvedValue([])})
it('shares one successful identity read across the same workflow read-only pages', async()=>{
  api.listWorkflows.mockResolvedValue(rows('A','Alpha'))
  const {router,state}=await renderAt('/workflow/A/logs')
  expect(state.value).toEqual(identity('A','Alpha'))
  await router.push('/workflow/A/monitoring');await flushPromises()
  expect(state.value.name).toBe('Alpha');expect(api.listWorkflows).toHaveBeenCalledTimes(1)
})
it('clears A fields as B starts and rejects A success arriving after B',async()=>{
  const a=deferred<ReturnType<typeof rows>>(), b=deferred<ReturnType<typeof rows>>()
  api.listWorkflows.mockReturnValueOnce(a.promise).mockReturnValueOnce(b.promise)
  const {router,state}=await renderAt('/workflow/A/logs')
  await router.push('/workflow/B/logs');await flushPromises()
  expect(state.value).toEqual({workflowId:'B',name:null,kind:null,status:null,version:null})
  b.resolve(rows('B','Beta',8));await flushPromises();a.resolve(rows('A','stale A'));await flushPromises()
  expect(state.value).toEqual(identity('B','Beta',8))
})
it('does not accept the first A response after an A to B to A cycle',async()=>{
  const first=deferred<ReturnType<typeof rows>>()
  api.listWorkflows.mockReturnValueOnce(first.promise).mockResolvedValueOnce(rows('B')).mockResolvedValueOnce(rows('A','New A',9))
  const {router,state}=await renderAt('/workflow/A/logs')
  await router.push('/workflow/B/logs');await flushPromises();await router.push('/workflow/A/logs');await flushPromises()
  first.resolve(rows('A','Old A',1));await flushPromises()
  expect(state.value).toEqual(identity('A','New A',9))
})
it('old failures cannot erase the current workflow identity',async()=>{
  const a=deferred<ReturnType<typeof rows>>()
  api.listWorkflows.mockReturnValueOnce(a.promise).mockResolvedValueOnce(rows('B','Beta',8))
  const {router,state}=await renderAt('/workflow/A/logs');await router.push('/workflow/B/logs');await flushPromises()
  expect(api.listWorkflows).toHaveBeenCalledTimes(2);a.reject(new Error('late A'));await flushPromises();expect(state.value.name).toBe('Beta')
})
it('newer document and canonical save metadata supersede a pending summary of the same ID',async()=>{
  const old=deferred<ReturnType<typeof rows>>();api.listWorkflows.mockReturnValueOnce(old.promise)
  const {router,state}=await renderAt('/workflow/A/logs')
  await router.push('/workflow/A/design');source.value=identity('A','Edited A',8);await flushPromises()
  old.resolve(rows('A','Old A',7));await flushPromises()
  expect(state.value).toEqual(identity('A','Edited A',8))
  await router.push('/workflow/A/api');source.value=identity('A','Canonical API',9);await flushPromises()
  expect(state.value.name).toBe('Canonical API')
})
it('document publishers track reused IDs without accepting the prior document',async()=>{
  source.value=identity('A','Alpha');const {router,state}=await renderAt('/workflow/A/design')
  await router.push('/workflow/B/design');await flushPromises();expect(state.value.name).toBeNull()
  source.value=identity('B','Beta');await flushPromises();expect(state.value.name).toBe('Beta')
  source.value=identity('A','late Alpha');await flushPromises();expect(state.value.name).toBe('Beta')
  expect(api.listWorkflows).not.toHaveBeenCalled()
})
it('a missing summary does not invent kind, status, or version',async()=>{
  const {state,wrapper}=await renderAt('/workflow/missing/logs')
  expect(state.value).toEqual({workflowId:'missing',name:null,kind:null,status:null,version:null});expect(wrapper.text()).toContain('read only')
})
it('does not cache failures and retries on the next read-only section',async()=>{
  api.listWorkflows.mockRejectedValueOnce(new Error('unavailable')).mockResolvedValueOnce(rows('A','Recovered'))
  const {router,state}=await renderAt('/workflow/A/logs');expect(state.value.name).toBeNull()
  await router.push('/workflow/A/monitoring');await flushPromises();expect(state.value.name).toBe('Recovered');expect(api.listWorkflows).toHaveBeenCalledTimes(2)
})
it('clears identity on logout and ignores responses and source updates after leaving',async()=>{
  const old=deferred<ReturnType<typeof rows>>();api.listWorkflows.mockReturnValueOnce(old.promise)
  const {router,state}=await renderAt('/workflow/A/logs');await router.push('/login');await flushPromises()
  old.resolve(rows('A'));source.value=identity('A');await flushPromises()
  expect(state.value).toEqual({workflowId:null,name:null,kind:null,status:null,version:null})
})
it('unmount invalidates a pending summary',async()=>{
  const old=deferred<ReturnType<typeof rows>>();api.listWorkflows.mockReturnValueOnce(old.promise)
  const {wrapper,state}=await renderAt('/workflow/A/logs');wrapper.unmount();old.resolve(rows('A'));await flushPromises()
  expect(state.value.name).toBeNull()
})
it('uses current new document data without requesting server metadata',async()=>{
  source.value=identity('typed-but-unsaved','New draft',1)
  const {state}=await renderAt('/workflow/new/design');expect(state.value.name).toBe('New draft');expect(api.listWorkflows).not.toHaveBeenCalled()
})
