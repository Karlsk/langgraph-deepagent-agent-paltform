import { computed, onScopeDispose, ref, watch } from 'vue'
import { getWorkflowRun, getWorkflowRunTree, type WorkflowRunDetail, type WorkflowRunTreeRow } from '@/api/workflow'
import type { RunInstanceKey } from '@/workflow/runIdentity'
import { projectAuditInstances } from '@/workflow/v2RunOverlay'

/** Owner-scoped authorized audit cache. Presentation never owns requests or a DSL. */
export function useWorkflowRunAudit(workflowId: () => string, runId: () => string | null) {
  const tree = ref<WorkflowRunTreeRow[]>([])
  const detailsByRun = ref<Record<string, WorkflowRunDetail>>({})
  const selectedRunId = ref<string | null>(runId())
  const selectedInstance = ref<RunInstanceKey | null>(null)
  const loading = ref(false), error = ref('')
  const detail = computed(()=>selectedRunId.value ? detailsByRun.value[selectedRunId.value] ?? null : null)
  const rootId = ref<string | null>(null)
  const instances = computed(()=>projectAuditInstances(rootId.value ?? '',tree.value,Object.values(detailsByRun.value).flatMap(d=>d.nodes ?? [])))
  let generation = 0, selection = 0, disposed = false
  let abort = new AbortController(), loaded = false
  let pending: Promise<void> | null = null
  const reads = new Map<string,{ promise:Promise<WorkflowRunDetail>; abort:AbortController }>()
  function stopReads():void { for(const read of reads.values())read.abort.abort();reads.clear() }
  function reset(): void {
    generation++; selection++; abort.abort(); abort = new AbortController(); pending = null; stopReads(); loaded = false
    detailsByRun.value = {}; tree.value = []; rootId.value = null; selectedRunId.value = runId(); selectedInstance.value = null; loading.value = false; error.value = ''
  }
  async function read(workflow: string, id: string, current: number): Promise<WorkflowRunDetail> {
    const cached = detailsByRun.value[id]
    if (cached?.workflow_id === workflow && cached.status !== 'running') return cached
    const key = `${workflow}:${id}`
    const existing = reads.get(key)
    if (existing) return existing.promise
    const requestAbort = new AbortController()
    const request = getWorkflowRun(workflow,id,requestAbort.signal).then(value=>{
      if (requestAbort.signal.aborted || value.run_id !== id || value.workflow_id !== workflow) throw new Error('audit_identity_mismatch')
      if (current === generation && !disposed) detailsByRun.value = {...detailsByRun.value,[id]:value}
      return value
    }).finally(()=>{if(current===generation && reads.get(key)?.promise===request)reads.delete(key)})
    reads.set(key,{promise:request,abort:requestAbort})
    return request
  }

  function load(): Promise<void> {
    if (disposed || !runId() || !workflowId()) return Promise.resolve()
    if (pending) return pending
    if (loaded) return readSelected()
    const current = generation, requestSelection = selection, ownerId = runId()!, workflow = workflowId()
    loading.value = true; error.value = ''
    pending = (async()=>{
      try {
        const initial = await read(workflow,ownerId,current)
        if(current!==generation || disposed)return
        const root = initial.root_run_id ?? initial.run_id
        const rows = await getWorkflowRunTree(workflow,root,abort.signal)
        if(current!==generation || disposed)return
        if (!rows.some(row=>row.run_id===ownerId && row.workflow_id===workflow) || !rows.some(row=>row.run_id===root && row.parent_run_id===null)) throw new Error('audit_tree_identity_mismatch')
        tree.value = rows; rootId.value = root
        loaded = initial.status !== 'running' && rows.every(row=>row.status !== 'running')
        if (requestSelection === selection && selectedRunId.value !== ownerId) await readSelected()
      } catch { if(current===generation && requestSelection===selection)error.value='无法读取运行审计，请重试。' }
      finally { if(current===generation){pending=null;if(requestSelection===selection)loading.value=false} }
    })()
    return pending
  }
  async function selectRun(id: string): Promise<void> {
    if(disposed)return
    const row=tree.value.find(row=>row.run_id===id)
    if(!row)return
    stopReads()
    selection++
    selectedRunId.value=id;selectedInstance.value=null
    await readSelected()
  }
  async function readSelected(): Promise<void> {
    const id=selectedRunId.value, row=tree.value.find(row=>row.run_id===id)
    if (!id || !row || disposed) return
    const current=generation, selected=selection
    error.value='';loading.value=true
    try { await read(row.workflow_id,id,current) }
    catch {if(current===generation && selected===selection)error.value='无法读取运行审计，请重试。'}
    finally {if(current===generation && selected===selection)loading.value=false}
  }
  function selectInstance(key: RunInstanceKey | null): void {
    if (disposed) return
    if (key?.kind==='audit' && !instances.value.some(i=>i.run_id===key.runId && String(i.id)===key.id)) return
    if (key && key.runId !== selectedRunId.value) {
      stopReads();selection++;selectedRunId.value=key.runId;loading.value=false;error.value=''
    }
    selectedInstance.value=key
  }
  watch([workflowId,runId],reset,{flush:'sync'})
  onScopeDispose(()=>{disposed=true;generation++;selection++;abort.abort();stopReads()})
  return { detail,tree,detailsByRun,instances,loading,error,selectedRunId,selectedInstance,load,selectRun,selectInstance }
}
export type WorkflowRunAuditController = ReturnType<typeof useWorkflowRunAudit>
