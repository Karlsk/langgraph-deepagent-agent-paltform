import { beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, ref } from 'vue'
import { useSubworkflowContract } from '@/composables/useSubworkflowContract'

const api = vi.hoisted(() => ({ listWorkflowVersions: vi.fn(), getWorkflowVersionContract: vi.fn() }))
vi.mock('@/api/workflow', () => api)
const contract = (id: string, version: number) => ({ workflow_id: id, version, schema_version: '2', kind: 'task', status: 'draft', body_hash: 'a'.repeat(64), descriptor_revision: 'b'.repeat(64), inputs: [{ key: 'required', type: 'int', required: true, description: 'count' }, { key: 'optional', type: 'bool', required: false, default: false, description: '' }], outputs: [] })
beforeEach(() => {
  vi.clearAllMocks()
  api.listWorkflowVersions.mockResolvedValue({ items: [{ version: 4, kind: 'task', status: 'draft' }], total: 1 })
  api.getWorkflowVersionContract.mockImplementation(async (id, version) => contract(id, version))
})
function state(id = 'child', version: number | null = null) {
  const source = ref({ workflowId: id, version })
  const scope = effectScope()
  const reader = scope.run(() => useSubworkflowContract(() => source.value))!
  return { source, scope, reader }
}
describe('exact child contract requests', () => {
  it('initializes an automatic required contract before mapping preflight without changing the draft pin', async () => {
    const { reader, scope, source } = state()
    await reader.refresh()
    expect(api.listWorkflowVersions).toHaveBeenCalledWith('child', 1, 1)
    expect(api.getWorkflowVersionContract).toHaveBeenCalledWith('child', 4)
    expect(api.listWorkflowVersions.mock.invocationCallOrder[0]).toBeLessThan(api.getWorkflowVersionContract.mock.invocationCallOrder[0])
    expect(reader.contract.value?.inputs[0].required).toBe(true)
    expect(reader.authoritative.value).toBe(true)
    expect(source.value.version).toBeNull()
    scope.stop()
  })
  it('ignores a late A contract after B was selected and never reuses cached authority after a failed read', async () => {
    let resolveA!: (value: unknown) => void
    api.getWorkflowVersionContract.mockImplementationOnce(() => new Promise(resolve => { resolveA = resolve }))
    const { reader, scope, source } = state('A', 1)
    const pendingA = reader.refresh()
    source.value = { workflowId: 'B', version: 2 }
    expect(reader.contract.value).toBeNull()
    await reader.refresh()
    resolveA(contract('A', 1)); await pendingA
    expect(reader.contract.value?.workflow_id).toBe('B')
    api.getWorkflowVersionContract.mockRejectedValueOnce(new Error('bad hash on server'))
    await reader.refresh()
    expect(reader.authoritative.value).toBe(false)
    expect(reader.contract.value).toBeNull()
    expect(reader.error.value).toBeTruthy()
    expect(api.getWorkflowVersionContract).toHaveBeenCalledTimes(3)
    scope.stop()
  })
  it('rejects a non-task highest version without selecting an older row', async () => {
    api.listWorkflowVersions.mockResolvedValue({ items: [{ version: 4, kind: 'chat' }, { version: 3, kind: 'task' }], total: 2 })
    const { reader, scope } = state()
    await reader.refresh()
    expect(reader.error.value).toBeTruthy()
    expect(api.getWorkflowVersionContract).not.toHaveBeenCalled()
    scope.stop()
  })
  it('checks exact response identity, hash and I/O shape on every read', async () => {
    const { reader, scope } = state('child', 2)
    for (const invalid of [{ ...contract('wrong', 2) }, { ...contract('child', 2), body_hash: 'bad' }, { ...contract('child', 2), status: ['draft'] }, { ...contract('child', 2), inputs: [{ key: 'required', type: 'union' }] }]) {
      api.getWorkflowVersionContract.mockResolvedValueOnce(invalid)
      await reader.refresh()
      expect(reader.authoritative.value).toBe(false)
    }
    await reader.refresh()
    expect(reader.authoritative.value).toBe(true)
    expect(api.listWorkflowVersions).not.toHaveBeenCalled()
    expect(reader.contract.value?.inputs[1].default).toBe(false)
    scope.stop()
  })
})
