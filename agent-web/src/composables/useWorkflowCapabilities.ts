/** All authenticated team members can manage workflows; there is no role gate. */
import { computed } from 'vue'

const canEdit = computed(() => true)
const loaded = computed(() => true)

export function useWorkflowCapabilities() {
  // Preserve callers' refresh hook without issuing an obsolete permission request.
  async function refresh(): Promise<void> {}
  return { canEdit, loaded, refresh }
}
