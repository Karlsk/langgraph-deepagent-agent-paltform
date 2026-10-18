// @vitest-environment happy-dom
import { effectScope } from 'vue'
import { expect, it, vi } from 'vitest'
import { useWorkflowInspector } from '@/composables/useWorkflowInspector'

it('keeps target identity when hiding and reopening, without asking for a same-target refresh', async () => {
 const scope = effectScope(); const guard = vi.fn().mockResolvedValue(true)
 const inspector = scope.run(() => useWorkflowInspector(guard))!
 await inspector.request({ kind: 'node', key: 'a' }); const target = inspector.target.value
 await inspector.request(null); expect(inspector.target.value).toBe(target); expect(inspector.visible.value).toBe(false)
 await inspector.request({ kind: 'node', key: 'a' }); expect(inspector.target.value).toBe(target); expect(inspector.visible.value).toBe(true)
 expect(guard).toHaveBeenCalledTimes(2); scope.stop()
})
it('does not switch when the draft guard refuses', async () => {
 const scope = effectScope(); const inspector = scope.run(() => useWorkflowInspector(async () => false))!
 expect(await inspector.request({ kind: 'properties' })).toBe(false)
 expect(inspector.target.value).toEqual({ kind: 'structure' }); expect(inspector.visible.value).toBe(true); scope.stop()
})
it.each(['new-request', 'reset', 'dispose'])('ignores a late accepted guard after %s', async transition => {
 let accept!: (value: boolean) => void
 const guard = vi.fn().mockImplementationOnce(() => new Promise<boolean>(resolve => { accept = resolve })).mockResolvedValue(true)
 const scope = effectScope(); const inspector = scope.run(() => useWorkflowInspector(guard))!
 const pending = inspector.request({ kind: 'node', key: 'a' })
 if (transition === 'new-request') await inspector.request({ kind: 'properties' })
 else if (transition === 'reset') inspector.reset()
 else scope.stop()
 const before = inspector.target.value; accept(true)
 expect(await pending).toBe(false); expect(inspector.target.value).toBe(before); scope.stop()
})
