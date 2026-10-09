import { computed, onScopeDispose, ref, shallowRef, watch } from 'vue'
import { exportWorkflowSnippet, prepareWorkflowSnippet } from '@/api/workflow'
import { getUserToken } from '@/utils/authStorage'
import { cloneV2Value, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { parseSnippetJson, type SnippetBindingDTO, type SnippetDocumentDTO, type SnippetExportResponseDTO, type SnippetPatchDTO, type SnippetPrepareResponseDTO } from '@/workflow/v2Snippet'
import { issuesFromV2Error, type LocatedV2Issue } from '@/workflow/v2Issues'

export interface WorkflowSnippetOptions {
  capture: () => { definition: WorkflowDefinitionV2DTO; selectedNodeKeys: string[]; canEdit: boolean; inputReady: boolean; anchor: { x: number; y: number } } | null
  applyPatch: (patch: SnippetPatchDTO, anchor: { x: number; y: number }) => void
}

/** All temporary inputs/results belong to this scope. Raw local stamps, never server hashes. */
export function useWorkflowSnippet(options: WorkflowSnippetOptions) {
  const visible = ref(false)
  const mode = ref<'copy' | 'paste'>('copy')
  const pasteText = ref('')
  const bindings = ref<SnippetBindingDTO[]>([])
  const exported = shallowRef<SnippetExportResponseDTO | null>(null)
  const prepared = shallowRef<SnippetPrepareResponseDTO | null>(null)
  const copyText = ref('')
  const manualCopy = ref(false)
  const loading = ref(false)
  const error = ref('')
  const fieldIssues = ref<LocatedV2Issue[]>([])
  let generation = 0
  let controller: AbortController | null = null
  let previewStamp: string | null = null
  const stamp = () => JSON.stringify({ capture: options.capture(), text: pasteText.value, bindings: bindings.value, token: getUserToken() })
  function invalidate(): void {
    generation++
    controller?.abort(); controller = null
    previewStamp = null; prepared.value = null; exported.value = null; copyText.value = ''; manualCopy.value = false
    loading.value = false; error.value = ''; fieldIssues.value = []
  }
  watch(stamp, invalidate, { flush: 'sync' })
  const inputReady = computed(() => { const current = options.capture(); return current?.canEdit === true && current.inputReady })
  const canApply = computed(() => inputReady.value && !loading.value && prepared.value?.ready_to_apply === true && prepared.value.prepared !== null && previewStamp === stamp())
  function close(): void { invalidate(); visible.value = false; pasteText.value = ''; bindings.value = [] }
  function open(nextMode: 'copy' | 'paste'): void { close(); mode.value = nextMode; visible.value = true }
  function begin() {
    const capture = options.capture()
    if (!visible.value || !capture?.canEdit || !capture.inputReady || loading.value) return null
    invalidate()
    controller = new AbortController()
    const signal = controller.signal
    const current = generation
    const original = stamp()
    const snapshot = cloneV2Value(capture)
    loading.value = true
    return { snapshot, signal, current, original }
  }
  function current(request: NonNullable<ReturnType<typeof begin>>): boolean {
    if (request.current === generation && request.original !== stamp()) invalidate()
    return request.current === generation && !request.signal.aborted && visible.value
  }
  function failed(reason: unknown, definition: WorkflowDefinitionV2DTO): void {
    fieldIssues.value = issuesFromV2Error(reason, definition)
    error.value = reason instanceof Error && !('response' in reason) ? reason.message : '片段请求失败，请检查定位信息并重新预览。'
  }
  async function exportSelection(): Promise<void> {
    if (mode.value !== 'copy' || !options.capture()?.selectedNodeKeys.length) return
    const request = begin(); if (!request) return
    try {
      const response = await exportWorkflowSnippet(request.snapshot.definition.workflow_id, request.snapshot.definition, request.snapshot.selectedNodeKeys, request.signal)
      if (!current(request)) return
      const isolated = cloneV2Value(response)
      const text = JSON.stringify(isolated.snippet, null, 2)
      exported.value = isolated; copyText.value = text; previewStamp = request.original
    } catch (reason) { if (current(request)) failed(reason, request.snapshot.definition) }
    finally { if (current(request)) loading.value = false }
  }
  async function prepare(): Promise<void> {
    if (mode.value !== 'paste') return
    const request = begin(); if (!request) return
    try {
      const document = parseSnippetJson(pasteText.value) as SnippetDocumentDTO
      const response = await prepareWorkflowSnippet(request.snapshot.definition.workflow_id, request.snapshot.definition, document, cloneV2Value(bindings.value), request.signal)
      if (!current(request)) return
      prepared.value = cloneV2Value(response); previewStamp = request.original
    } catch (reason) { if (current(request)) failed(reason, request.snapshot.definition) }
    finally { if (current(request)) loading.value = false }
  }
  function apply(): void {
    if (!canApply.value || !prepared.value?.prepared || !previewStamp || previewStamp !== stamp()) return
    const capture = options.capture(); if (!capture) return
    const patch = cloneV2Value(prepared.value.prepared)
    const anchor = { ...capture.anchor }
    // Consume before invoking the caller: synchronous reactive updates and reentry cannot reuse it.
    invalidate()
    try { options.applyPatch(patch, anchor); close() }
    catch (reason) { failed(reason, capture.definition) }
  }
  async function copyJson(): Promise<void> {
    if (!visible.value || mode.value !== 'copy' || !copyText.value || previewStamp !== stamp()) return
    const currentGeneration = generation; const text = copyText.value
    try { await navigator.clipboard.writeText(text) }
    catch { if (currentGeneration === generation && visible.value) manualCopy.value = true }
  }
  onScopeDispose(close)
  return { visible, mode, pasteText, bindings, exported, prepared, copyText, manualCopy, loading, error, fieldIssues, inputReady, canApply, open, close, exportSelection, prepare, apply, copyJson }
}
