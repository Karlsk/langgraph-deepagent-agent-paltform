import { onScopeDispose, watch, type ComputedRef } from 'vue'
import { draftOwnerId, type DraftOwner, type FieldDraftRegistration } from '@/workflow/fieldDrafts'
import { useWorkflowFieldDrafts } from './useWorkflowFieldDrafts'

/** Mounted ownership and retained text have independent lifetimes. */
export function useWorkflowEditorDrafts(owner: ComputedRef<DraftOwner>) {
  const drafts = useWorkflowFieldDrafts()
  let registration: FieldDraftRegistration | null = null
  watch(() => draftOwnerId(owner.value), () => { registration?.dispose(); registration = drafts.register(owner.value) }, { immediate: true })
  onScopeDispose(() => registration?.dispose())
  return { setError: (error: string | null) => registration?.setError(error) }
}
