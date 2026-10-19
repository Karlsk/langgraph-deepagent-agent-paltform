<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import type { WorkflowRunDetail } from '@/api/workflow'
import type { WorkflowDefinitionV2DTO, VariableCatalogDTO } from '@/workflow/v2Model'
import type { NodeDescriptorCollectionDTO } from '@/workflow/nodeDescriptors'
import { declarationRows, inspectAuditValue, type InspectionTarget, type InspectionSelection } from '@/workflow/variableInspection'
const props = defineProps<{ definition: WorkflowDefinitionV2DTO; catalog: VariableCatalogDTO | null; descriptors: NodeDescriptorCollectionDTO | null; view: 'declarations' | 'values'; target: InspectionTarget | null; detail: WorkflowRunDetail | null; currentRevision: number; catalogUsable: boolean }>()
const search = ref('')
const selected = shallowRef<InspectionSelection | null>(null)
const expanded = ref(new Set<string>())
const limit = ref(100)
const feedback = ref('')
let copyGeneration = 0
const pathId = (side: string, path: string[]) => JSON.stringify([side, path])
const rows = computed(() => declarationRows(props.definition, props.catalogUsable ? props.catalog : null, props.descriptors)
  .filter(row => `${row.label} ${JSON.stringify(row.path)}`.toLowerCase().includes(search.value.toLowerCase())))
const namespaces = computed(() => [...new Set(rows.value.map(row => row.namespace))])
const chosen = computed(() => props.target && selected.value ? inspectAuditValue(props.detail, props.target, selected.value) : null)
const node = computed(() => props.target?.instance?.kind === 'audit' ? props.detail?.nodes?.find(row => row.run_id === props.target?.runId && String(row.id) === props.target?.instance?.id) : null)
interface ValueRow { side: 'inputs' | 'outputs'; path: string[]; container: boolean }
const valueRows = computed(() => {
  const result: ValueRow[] = []
  if (!props.target) return result
  function visit(side: 'inputs' | 'outputs', path: string[], value: unknown): void {
    const container = value !== null && typeof value === 'object'
    result.push({ side, path, container })
    if (result.length >= limit.value || !container || !expanded.value.has(pathId(side, path))) return
    for (const key of Object.keys(value as object)) {
      if (result.length >= limit.value) break
      visit(side, [...path, key], (value as Record<string, unknown>)[key])
    }
  }
  for (const side of ['inputs', 'outputs'] as const) {
    const source = inspectAuditValue(props.detail, props.target, { target: props.target, side, path: [] })
    if (source.state === 'recorded') visit(side, [], source.value)
  }
  return result
})
const values = computed(() => valueRows.value.filter(row => `${row.side} ${JSON.stringify(row.path)}`.toLowerCase().includes(search.value.toLowerCase())))
function toggle(side: string, path: string[]): void {
  const next = new Set(expanded.value), key = pathId(side, path)
  if (next.has(key)) next.delete(key); else next.add(key)
  expanded.value = next
}
function choose(row: ValueRow): void {
  if (props.target) selected.value = { target: { ...props.target, instance: props.target.instance ? { ...props.target.instance } : null }, side: row.side, path: [...row.path] }
}
async function copy(): Promise<void> {
  const value = chosen.value
  if (!value?.canCopy) return
  const current = ++copyGeneration
  try { await navigator.clipboard.writeText(JSON.stringify(value.value, null, 2)); if (current === copyGeneration) feedback.value = '已复制当前可展示记录。' }
  catch { if (current === copyGeneration) feedback.value = '复制失败，请重试。' }
}
watch([() => props.definition.workflow_id, () => props.target?.rootRunId], () => { selected.value = null; expanded.value = new Set(); search.value = ''; limit.value = 100 }, { flush: 'sync' })
watch(() => [JSON.stringify(props.target), props.detail, selected.value], () => { copyGeneration++; feedback.value = '' }, { flush: 'sync' })
</script>
<template>
<section data-testid="variable-inspector" class="variable-inspector" aria-label="只读变量检查">
 <label>搜索名称 / 已展开路径 <input data-testid="inspection-search" v-model="search" /></label>
 <template v-if="view === 'declarations'">
  <p data-testid="inspection-authority">{{ catalogUsable && catalog ? '权威声明目录' : '暂定声明目录（当前文档，待校验）' }} · revision {{ currentRevision }}；声明不保证运行时有值。secrets与配置值不展示。</p>
  <section v-for="namespace in namespaces" :key="namespace"><h4>{{ namespace }}</h4><ul><li v-for="row in rows.filter(row => row.namespace === namespace)" :key="JSON.stringify(row.path)" data-testid="declaration-row"><strong>{{ row.label }}</strong> · {{ row.type }} · {{ JSON.stringify(row.path) }} · {{ row.scopeHint }}<span v-if="row.description"> · {{ row.description }}</span></li></ul></section>
  <p v-if="!rows.length">没有匹配的声明。</p>
 </template>
 <template v-else>
  <p v-if="target">审计 {{ target.workflowId }} / {{ target.runId }} · {{ target.instance ? `${target.instance.kind} / ${target.instance.id}` : '运行记录' }} · v{{ detail?.workflow_version ?? '未记录' }}<span v-if="node"> · {{ node.node_key }} · 轮次 {{ node.iteration_index ?? '未记录' }} · attempt {{ node.attempt ?? '未记录' }} · sub_run {{ node.sub_run_id ?? '未记录' }}</span></p>
  <p v-if="target?.workflowId !== definition.workflow_id">当前根目录不适用；子工作流契约未加载，展示其审计值。</p>
  <p v-else-if="detail && detail.workflow_version !== definition.version">契约差异：当前文档 v{{ definition.version }}，审计 v{{ detail.workflow_version ?? '未记录' }}；值按审计原样显示。</p>
  <p v-if="!values.length">尚无所选审计记录或匹配路径，未记录 / 无法确定。sys/state/config未记录时不会补默认值。</p>
  <ul><li v-for="row in values" :key="pathId(row.side,row.path)"><button v-if="row.container" :data-testid="row.path.length ? 'inspect-expand' : `inspect-expand-${row.side}`" :data-path="JSON.stringify(row.path)" :aria-expanded="expanded.has(pathId(row.side,row.path))" class="app-btn app-btn--secondary" @click="toggle(row.side,row.path)">{{ expanded.has(pathId(row.side,row.path)) ? '收起' : '展开' }}</button> <button data-testid="inspect-select" :data-side="row.side" :data-path="JSON.stringify(row.path)" class="app-btn app-btn--secondary" @click="choose(row)">{{ row.side }} {{ JSON.stringify(row.path) }}</button></li></ul>
  <button v-if="valueRows.length >= limit" class="app-btn app-btn--secondary" @click="limit += 100">继续显示已返回字段</button>
  <p v-if="selected" data-testid="inspection-selected-status">{{ chosen?.state === 'recorded' ? '所选审计字段' : '所选字段失效：未记录 / 无法确定，请重新选择。' }} · {{ selected.target.runId }} · {{ selected.side }} {{ JSON.stringify(selected.path) }}</p>
  <pre v-if="chosen?.state === 'recorded'" data-testid="inspection-value">{{ JSON.stringify(chosen.value, null, 2) }}</pre>
  <button data-testid="inspection-copy" class="app-btn app-btn--secondary" :disabled="!chosen?.canCopy" @click="copy">复制所选可展示记录</button><p v-if="feedback" role="status">{{ feedback }}</p>
 </template>
</section>
</template>
<style scoped>
.variable-inspector { font-size:12px; min-width:0; overflow-wrap:anywhere; }
label { display:flex;gap:8px;align-items:center; } input { min-width:0;max-width:100%; } p,h4 { margin:8px 0; } ul { margin:4px 0;padding-left:18px; } li { margin:3px 0; }
pre { white-space:pre-wrap;overflow-wrap:anywhere;max-height:240px;overflow:auto; } button { max-width:100%;white-space:normal;overflow-wrap:anywhere; }
</style>
