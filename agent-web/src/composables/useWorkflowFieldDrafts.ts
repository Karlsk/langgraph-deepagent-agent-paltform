import { computed, inject, provide, reactive } from 'vue'
import { WORKFLOW_FIELD_DRAFTS, draftOwnerId, draftWithin, type DraftOwner, type FieldDraft, type WorkflowFieldDrafts } from '@/workflow/fieldDrafts'

/** One controller per designer page; a standalone editor can own an isolated controller too. */
export function createWorkflowFieldDrafts(): WorkflowFieldDrafts {
  const entries = reactive(new Map<string, { owner: DraftOwner; draft: FieldDraft }>())
  function discardField(owner: DraftOwner): void {
    for (const [id, entry] of entries) if (draftWithin(owner, entry.owner)) entries.delete(id)
  }
  return {
    read: owner => entries.get(draftOwnerId(owner))?.draft ?? null,
    write: (owner, draft) => entries.set(draftOwnerId(owner), { owner: { nodeKey: owner.nodeKey, fieldPath: [...owner.fieldPath] }, draft: { ...draft } }),
    clear: owner => { entries.delete(draftOwnerId(owner)) },
    discardField,
    discardNode: nodeKey => { for (const [id, entry] of entries) if (entry.owner.nodeKey === nodeKey) entries.delete(id) },
    reset: () => { entries.clear() },
    blockingReasons: computed(() => [...entries.values()].filter(entry => entry.draft.error !== null)
      .map(entry => ({ owner: { nodeKey: entry.owner.nodeKey, fieldPath: [...entry.owner.fieldPath] }, error: entry.draft.error! }))),
  }
}
export function useWorkflowFieldDrafts(): WorkflowFieldDrafts {
  const existing = inject(WORKFLOW_FIELD_DRAFTS, null)
  if (existing) return existing
  const own = createWorkflowFieldDrafts()
  provide(WORKFLOW_FIELD_DRAFTS, own)
  return own
}
