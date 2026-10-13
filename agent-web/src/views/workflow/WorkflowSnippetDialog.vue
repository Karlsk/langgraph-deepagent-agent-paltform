<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { useWorkflowSnippet } from '@/composables/useWorkflowSnippet'
import { parseSnippetJson, type SnippetDependencyDTO, type SnippetDocumentDTO, type SnippetVariableDTO } from '@/workflow/v2Snippet'
const props = defineProps<{ state: ReturnType<typeof useWorkflowSnippet>; nodeNames?: Record<string, string> | null }>()
const nameOf = (key: string): string => props.nodeNames?.[key] ?? key
const { visible, mode, pasteText, bindings, exported, prepared, copyText, manualCopy, loading, error, fieldIssues, inputReady, canApply } = props.state
// Retain catalog metadata while editing bindings invalidates the applicable preview.
const requirements = ref<SnippetDependencyDTO[]>([])
const variables = ref<SnippetVariableDTO[]>([])
const keyMapping = ref<Record<string, string>>({})
watch(prepared, value => { if (value) { requirements.value = value.requirements; variables.value = value.variables; keyMapping.value = value.key_mapping } })
watch(pasteText, () => { requirements.value = []; variables.value = []; keyMapping.value = {}; bindings.value = [] })
watch(visible, value => { if (!value) { requirements.value = []; variables.value = []; keyMapping.value = {} } })
// Rebuilt response uses identify actual value sites; incoming dependency metadata is ignored.
const bindingOptions = computed(() => {
  let snippet: SnippetDocumentDTO
  try { snippet = parseSnippetJson(pasteText.value) as SnippetDocumentDTO }
  catch { return [] }
  const loops = new Map(snippet.nodes.filter(node => node.type === 'loop').map(node => [node.key, node]))
  const bodyOwners = new Map<string, string>()
  for (const loop of loops.values()) {
    for (const key of loop.config.body as string[]) bodyOwners.set(key, loop.key)
  }
  return requirements.value.map(requirement => {
    const owners = requirement.uses.map(use => {
      const node = use[0] === 'nodes' ? snippet.nodes[Number(use[1])] : undefined
      const source = node?.key ?? snippet.edges[Number(use[1])]?.source
      const late = node?.type === 'loop' && use[2] === 'config' && ['exit_when', 'while'].includes(use[3] ?? '')
      const owner = late ? node.key : bodyOwners.get(source ?? '')
      const loop = loops.get(owner ?? '')
      const checkBefore = loop?.config.check_before_first
      const preBody = checkBefore === true || checkBefore === 1 || typeof checkBefore === 'string' && ['1', 'true', 't', 'yes', 'y', 'on'].includes(checkBefore.toLowerCase())
      return loop && !(late && preBody) ? loop : null
    })
    const options = new Map<string, { variable: SnippetVariableDTO; owners: string[] }>()
    for (const variable of variables.value) {
      if (variable.scope === 'loop_body' && (
        variable.path[0] !== 'sys' || !owners.length || owners.some(loop => !loop || variable.path[1] === 'iteration_item' && loop.config.while != null) ||
        !owners.some(loop => loop && keyMapping.value[loop.key] === variable.loop_key)
      )) continue
      const key = JSON.stringify(variable.path)
      const option = options.get(key) ?? { variable, owners: [] }
      if (variable.loop_key && !option.owners.includes(variable.loop_key)) option.owners.push(variable.loop_key)
      options.set(key, option)
    }
    return [...options.values()]
  })
})
const notices = computed(() => [...(prepared.value?.blocking_issues ?? []), ...(prepared.value?.draft_issues ?? []), ...(prepared.value?.warnings ?? [])])
function onDialogUpdate(value: boolean): void { if (!value) props.state.close() }
function bindingValue(path: string[]): string {
  const binding = bindings.value.find(item => JSON.stringify(item.source) === JSON.stringify(path))
  return binding ? JSON.stringify(binding.target) : ''
}
function bind(path: string[], event: Event): void {
  const value = (event.target as HTMLSelectElement).value
  const rest = bindings.value.filter(item => JSON.stringify(item.source) !== JSON.stringify(path))
  bindings.value = value ? [...rest, { source: [...path], target: JSON.parse(value) as string[] }] : rest
}
</script>

<template>
  <el-dialog :model-value="visible" :title="mode === 'copy' ? '复制节点片段' : '粘贴节点片段'" width="720px" @update:model-value="onDialogUpdate">
    <section class="workflow-snippet" data-workflow-snippet>
      <p>片段只加入当前草稿；外部连线和入口需要手动设置，保存与执行仍需正式校验。</p>
      <p v-if="!inputReady" role="alert">当前草稿或权限已改变，请先完成编辑再重新预览。</p>
      <template v-if="mode === 'copy'">
        <button data-testid="snippet-export" class="app-btn app-btn--secondary" :disabled="loading || !inputReady" @click="state.exportSelection()">预览选区</button>
        <template v-if="exported">
          <p>原选区：{{ exported.selected_node_keys.map(nameOf).join(', ') }}</p>
          <p>完整选区（包括 loop 扩选）：{{ exported.expanded_node_keys.map(nameOf).join(', ') }}</p>
          <ul><li v-for="(edge, index) in exported.omitted_edges" :key="index">省略连线：{{ nameOf(edge.source) }} → {{ nameOf(edge.target) }} · {{ edge.label }} {{ edge.has_condition ? '有条件' : '' }}</li></ul>
          <ul><li v-for="dependency in exported.snippet.dependencies" :key="JSON.stringify(dependency.path)">外部依赖：{{ dependency.path.join('/') }} · {{ dependency.type ?? '未知类型' }}</li></ul>
          <ul><li v-for="(notice, index) in exported.warnings" :key="index">{{ notice.code }} · {{ notice.field }} · {{ notice.message }}</li></ul>
          <textarea data-testid="snippet-copy-text" :value="copyText" readonly aria-label="可手动复制的片段 JSON" />
          <button data-testid="snippet-copy-json" class="app-btn app-btn--primary" @click="state.copyJson()">复制 JSON</button>
          <p v-if="manualCopy" role="status">剪贴板不可用，请选择上方 JSON 手动复制。</p>
        </template>
      </template>
      <template v-else>
        <textarea v-model="pasteText" data-testid="snippet-paste-text" aria-label="粘贴片段 JSON" placeholder="手动粘贴片段 JSON" />
        <p>每个完整外部路径都必须显式选择目标；同名候选不会自动绑定。</p>
        <label v-for="(requirement, index) in requirements" :key="JSON.stringify(requirement.path)" class="workflow-snippet__binding">
          {{ requirement.path.join('/') }} · {{ requirement.type ?? '未知类型' }}
          <select :data-testid="`snippet-binding-${index}`" :value="bindingValue(requirement.path)" :disabled="!inputReady" @change="bind(requirement.path, $event)">
            <option value="">请选择完整目标路径</option>
            <option v-for="option in bindingOptions[index]" :key="JSON.stringify(option.variable.path)" :value="JSON.stringify(option.variable.path)">{{ option.variable.path.join('/') }} · {{ option.variable.type ?? '未知类型' }} · {{ option.variable.scope }} {{ option.owners.join(', ') }}</option>
          </select>
        </label>
        <button data-testid="snippet-prepare" class="app-btn app-btn--secondary" :disabled="loading || !inputReady || !pasteText.trim()" @click="state.prepare()">准备并预览</button>
        <template v-if="prepared">
          <p>改名：<span v-for="(target, source) in prepared.key_mapping" :key="source">{{ source }} → {{ target }}； </span></p>
          <pre v-if="prepared.prepared">{{ JSON.stringify(prepared.prepared, null, 2) }}</pre>
          <p v-if="prepared.remaining_dependencies.length">仍需绑定：{{ prepared.remaining_dependencies.map(path => path.join('/')).join(', ') }}</p>
          <ul><li v-for="(notice, index) in notices" :key="index">{{ notice.code }} · {{ notice.field }} · {{ notice.message }}</li></ul>
        </template>
        <button data-testid="snippet-apply" class="app-btn app-btn--primary" :disabled="!canApply" @click="state.apply()">加入当前草稿</button>
      </template>
      <p v-if="error" role="alert">{{ error }}</p>
      <ul><li v-for="(issue, index) in fieldIssues" :key="index">{{ issue.field }} · {{ issue.message }}</li></ul>
    </section>
    <template #footer><button data-testid="snippet-close" class="app-btn app-btn--secondary" @click="state.close()">关闭</button></template>
  </el-dialog>
</template>

<style scoped>
.workflow-snippet { display: flex; flex-direction: column; gap: 12px; }
.workflow-snippet textarea { min-height: 180px; font-family: monospace; resize: vertical; }
.workflow-snippet pre { max-height: 240px; overflow: auto; }
.workflow-snippet__binding { display: flex; flex-direction: column; gap: 6px; }
</style>
