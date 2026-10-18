import { computed,ref } from 'vue'
import { vi } from 'vitest'
import type { WorkflowRunAuditController } from '@/composables/useWorkflowRunAudit'
import type { WorkflowRunDetail,WorkflowRunTreeRow } from '@/api/workflow'
import type { RunInstanceKey } from '@/workflow/runIdentity'
import type { CanvasExecution } from '@/workflow/v2RunOverlay'
export function auditFixture():WorkflowRunAuditController {
 const detailsByRun=ref<Record<string,WorkflowRunDetail>>({}),tree=ref<WorkflowRunTreeRow[]>([]),instances=ref<CanvasExecution[]>([]),selectedInstance=ref<RunInstanceKey|null>(null),selectedRunId=ref<string|null>(null)
 return {detail:computed(()=>selectedRunId.value?detailsByRun.value[selectedRunId.value]??null:null),detailsByRun,tree,instances:computed(()=>instances.value),selectedInstance,selectedRunId,loading:ref(false),error:ref(''),load:vi.fn().mockResolvedValue(undefined),selectRun:vi.fn().mockResolvedValue(undefined),selectInstance:vi.fn(key=>{selectedInstance.value=key})}
}
