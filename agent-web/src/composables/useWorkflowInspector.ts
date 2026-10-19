import { onScopeDispose, ref, shallowRef } from 'vue'

export type InspectorTarget = { kind: 'structure' | 'properties' | 'input' | 'output' | 'run' | 'versions' }
  | { kind: 'node'; key: string } | { kind: 'edge'; id: string }

/** Presentation only: the designer remains the sole document and draft owner. */
export function useWorkflowInspector(beforeChange: (from: InspectorTarget, to: InspectorTarget | null) => Promise<boolean>) {
  const target = shallowRef<InspectorTarget>({ kind: 'structure' })
  const visible = ref(true)
  let generation = 0
  let disposed = false
  async function request(next: InspectorTarget | null): Promise<boolean> {
    const current = ++generation
    if (disposed) return false
    if (next && JSON.stringify(next) === JSON.stringify(target.value)) { visible.value = true; return true }
    if (!await beforeChange(target.value, next) || disposed || current !== generation) return false
    if (next) target.value = next
    visible.value = next !== null
    return true
  }
  function reset(): void { generation++; target.value = { kind: 'structure' }; visible.value = true }
  onScopeDispose(() => { disposed = true; generation++ })
  return { target, visible, request, reset }
}
