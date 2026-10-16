import { inject, onBeforeUnmount, provide, readonly, shallowRef, watch, type InjectionKey, type Ref } from 'vue'
import type { RouteLocationNormalizedLoaded } from 'vue-router'
import { listWorkflows } from '@/api/workflow'

export type WorkflowAppSection = 'design' | 'api' | 'logs' | 'monitoring'
export interface WorkflowAppIdentity {
  workflowId: string | null
  name: string | null
  kind: 'task' | 'chat' | null
  status: 'draft' | 'published' | null
  version: number | null
}
type Source = Readonly<Ref<WorkflowAppIdentity | null>>
const SOURCE: InjectionKey<(source: Source) => void> = Symbol('workflow-app-identity')

function blank(workflowId: string | null): WorkflowAppIdentity {
  return { workflowId, name: null, kind: null, status: null, version: null }
}

/** App-owned read-only projection; never an editable document or global store. */
export function provideWorkflowAppIdentity(route: RouteLocationNormalizedLoaded): { identity: Readonly<Ref<WorkflowAppIdentity>> } {
  const identity = shallowRef<WorkflowAppIdentity>(blank(null))
  let scope: string | null = null
  let generation = 0
  let pending = false
  let valid = false
  let owner: symbol | null = null
  let alive = true
  const currentId = (): string | null => typeof route.params?.workflowId === 'string' ? route.params.workflowId : null

  watch(() => [route.meta.layout, route.meta.workflowSection, route.name, currentId()] as const, () => {
    const id = currentId()
    const nextScope = route.meta.layout !== 'workflow' ? null
      : route.name === 'workflow-new-design' ? 'new' : id ? 'id:' + id : null
    if (nextScope !== scope) {
      generation++
      pending = false
      valid = false
      scope = nextScope
      identity.value = blank(nextScope?.startsWith('id:') ? id : null)
    }
    if (!scope) return
    if (route.meta.workflowSection === 'design' || route.meta.workflowSection === 'api') {
      generation++
      pending = false
      return
    }
    if (valid || pending) return
    const request = ++generation
    pending = true
    void listWorkflows().then(rows => {
      if (!alive || request !== generation || currentId() !== id) return
      const row = rows.find(item => item.workflow_id === id)
      if (!row) return
      identity.value = { workflowId: id, name: row.name ?? null, kind: row.kind ?? null, status: row.status ?? null, version: row.version ?? null }
      valid = true
    }).catch(() => {
      // Keep the page usable. An unsuccessful read is retried on a later section.
    }).finally(() => {
      if (alive && request === generation) pending = false
    })
  }, { immediate: true, flush: 'sync' })

  provide(SOURCE, source => {
    const token = Symbol('identity-source')
    owner = token
    const stop = watch(source, value => {
      if (!alive || owner !== token || !scope || !value) return
      if (route.meta.workflowSection !== 'design' && route.meta.workflowSection !== 'api') return
      if (scope !== 'new' && value.workflowId !== currentId()) return
      generation++
      pending = false
      valid = true
      identity.value = { ...value }
    }, { immediate: true, flush: 'sync' })
    onBeforeUnmount(() => {
      stop()
      if (owner === token) owner = null
    })
  })
  onBeforeUnmount(() => {
    alive = false
    generation++
    identity.value = blank(null)
  })
  return { identity: readonly(identity) }
}

/** Focused view tests may mount a publisher without an App layout. */
export function useWorkflowIdentitySource(source: Source): void {
  inject(SOURCE, null)?.(source)
}
