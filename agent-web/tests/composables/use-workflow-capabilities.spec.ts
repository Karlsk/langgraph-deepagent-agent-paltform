import { beforeEach, describe, expect, it, vi } from 'vitest'

const workflowApiMock = { getWorkflowCapabilities: vi.fn() }
vi.mock('@/api/workflow', () => ({
  getWorkflowCapabilities: (...args: unknown[]) => workflowApiMock.getWorkflowCapabilities(...args),
}))

let module: typeof import('@/composables/useWorkflowCapabilities')
beforeEach(async () => {
  vi.clearAllMocks()
  vi.resetModules()
  module = await import('@/composables/useWorkflowCapabilities')
})

describe('shared workflow management', () => {
  it('shows management controls immediately on an authenticated page', () => {
    const { canEdit, loaded } = module.useWorkflowCapabilities()
    expect(canEdit.value).toBe(true)
    expect(loaded.value).toBe(true)
    expect(workflowApiMock.getWorkflowCapabilities).not.toHaveBeenCalled()
  })

  it.each(['false', 'unavailable'])('does not hide management behind an obsolete %s capability', async (result) => {
    if (result === 'false') workflowApiMock.getWorkflowCapabilities.mockResolvedValue({ can_edit: false })
    else workflowApiMock.getWorkflowCapabilities.mockRejectedValue(new Error('Network unavailable'))
    const { canEdit, loaded, refresh } = module.useWorkflowCapabilities()
    await refresh()
    await refresh()
    expect(canEdit.value).toBe(true)
    expect(loaded.value).toBe(true)
    expect(workflowApiMock.getWorkflowCapabilities).not.toHaveBeenCalled()
  })
})
