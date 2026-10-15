<script setup lang="ts">
import { computed, ref } from 'vue'
import type { VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { useWorkflowTools } from '@/composables/useWorkflowTools'
import BoundValueField from './BoundValueField.vue'
import LlmNodeForm from './LlmNodeForm.vue'
const props = withDefaults(defineProps<{ config: Record<string, unknown>; inputs?: Record<string, unknown>; readonly?: boolean; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null }>(), { inputs: () => ({}), readonly: false, catalog: null })
const emit = defineEmits<{ 'update:config': [value: Record<string, unknown>]; 'update:inputs': [value: Record<string, unknown>]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const { servers, tools, serversAvailable, toolsAvailable, loading, refresh } = useWorkflowTools()
const errors = ref<Record<string, boolean>>({})
function validity(key: string, invalid: boolean): void { errors.value[key] = invalid; emit('draft-validity', Object.values(errors.value).some(Boolean)) }
const toolsEditable = computed(() => props.inputs.tools === undefined || Array.isArray(props.inputs.tools))
const serversEditable = computed(() => props.config.mcp_servers === undefined || (Array.isArray(props.config.mcp_servers) && props.config.mcp_servers.every(value => typeof value === 'string')))
const toolNames = computed(() => Array.isArray(props.inputs.tools) ? props.inputs.tools.filter((value): value is string => typeof value === 'string' && !value.includes('${')) : [])
const serverNames = computed(() => Array.isArray(props.config.mcp_servers) ? props.config.mcp_servers.filter((value): value is string => typeof value === 'string') : [])
const serverRows = computed(() => [...new Set([...servers.value.map(row => row.name), ...serverNames.value])].map(name => ({ name, selected: serverNames.value.includes(name), available: serversAvailable.value && servers.value.some(row => row.name === name && row.enabled) })))
const toolRows = computed(() => [...new Set([...tools.value.map(row => row.name), ...toolNames.value])].map(name => {
  const entry = tools.value.find(row => row.name === name)
  return { name, selected: toolNames.value.includes(name), source: entry?.source === 'mcp' ? `MCP · ${entry.server}` : '内置', available: toolsAvailable.value && !!entry && (entry.source === 'builtin' || (serversAvailable.value && servers.value.some(server => server.name === entry.server && server.enabled))) }
}))
function configField(key: string, value: unknown, clear = false): void {
  if (props.readonly) return
  const next = { ...props.config }; if (clear) delete next[key]; else next[key] = value
  emit('draft-change'); emit('update:config', next)
}
function toolsList(value: unknown[]): void { if (!props.readonly) { emit('draft-change'); emit('update:inputs', { ...props.inputs, tools: value }) } }
function selectTool(name: string, selected: boolean): void {
  if (props.readonly || !toolsEditable.value || errors.value.llm) return
  const row = toolRows.value.find(row => row.name === name)
  if (selected && !row?.available) return
  const current = Array.isArray(props.inputs.tools) ? props.inputs.tools : []
  toolsList(selected ? [...current, name] : current.filter(value => value !== name))
}
function selectServer(name: string, selected: boolean): void {
  if (props.readonly || !serversEditable.value || errors.value.servers) return
  const row = serverRows.value.find(row => row.name === name)
  if (selected && !row?.available) return
  configField('mcp_servers', selected ? [...serverNames.value, name] : serverNames.value.filter(value => value !== name))
}
</script>
<template>
  <div class="react-node-form">
    <section><h3>可执行工具</h3><p>选择规范工具名，或选择 MCP 服务以使用该服务的全部工具；两者合并去重。工具执行可能产生外部影响，请核对授权范围。</p>
      <button type="button" class="app-btn app-btn--secondary" data-testid="react-resources-refresh" :disabled="loading" @click="refresh">刷新工具目录</button>
      <p v-if="!loading && (!serversAvailable || !toolsAvailable)" data-testid="react-resources-error" role="alert">部分目录加载失败，原有选择和高级绑定已保留；刷新后重试。</p>
      <p v-if="!toolsEditable">当前 tools 为高级绑定，原值保留。改为固定工具列表会替换整个绑定。</p>
      <button v-if="!toolsEditable" type="button" class="app-btn app-btn--secondary" data-testid="react-tools-use-list" :disabled="readonly || errors.llm" @click="toolsList([])">改为固定工具列表</button>
      <div class="react-node-form__choices"><label v-for="row in toolRows" :key="row.name"><input type="checkbox" :data-testid="`react-tool-${row.name}`" :checked="row.selected" :disabled="readonly || !toolsEditable || errors.llm || (!row.available && !row.selected)" @change="selectTool(row.name, ($event.target as HTMLInputElement).checked)">{{ row.name }} · {{ row.source }} {{ row.available ? '' : '（不可用，保留原选择）' }}</label></div>
      <h3>MCP 服务</h3>
      <p v-if="!serversEditable">当前 MCP 服务值形状需在高级设置中修正，原值已保留。</p>
      <div class="react-node-form__choices"><label v-for="row in serverRows" :key="row.name"><input type="checkbox" :data-testid="`react-server-${row.name}`" :checked="row.selected" :disabled="readonly || !serversEditable || errors.servers || (!row.available && !row.selected)" @change="selectServer(row.name, ($event.target as HTMLInputElement).checked)">{{ row.name }} {{ row.available ? '' : '（不可用，保留原选择）' }}</label></div>
      <BoundValueField :model-value="config.max_iterations" type="int" title="最大推理轮数" test-id="config-max_iterations" :field-path="['config', 'max_iterations']" :supports-ref="false" :supports-template="false" :readonly="readonly" @update:model-value="configField('max_iterations', $event)" @clear="configField('max_iterations', undefined, true)" @draft-validity="validity('iterations', $event)" @draft-change="emit('draft-change')" />
      <details><summary>高级 MCP 服务列表</summary><BoundValueField :model-value="config.mcp_servers" type="list" item-type="str" title="MCP 服务名称" test-id="config-mcp_servers" :field-path="['config', 'mcp_servers']" :supports-ref="false" :supports-template="false" :readonly="readonly" @update:model-value="configField('mcp_servers', $event)" @clear="configField('mcp_servers', undefined, true)" @draft-validity="validity('servers', $event)" @draft-change="emit('draft-change')" /></details>
    </section>
    <LlmNodeForm node-type="react" :show-agent-settings="false" :config="config" :inputs="inputs" :readonly="readonly" :definition="definition" :catalog="catalog" @update:config="emit('update:config', $event)" @update:inputs="emit('update:inputs', $event)" @draft-validity="validity('llm', $event)" @draft-change="emit('draft-change')" />
  </div>
</template>
<style scoped>.react-node-form, .react-node-form__choices { display: flex; flex-direction: column; gap: 8px; } p { font-size: 12px; color: var(--color-text-secondary); } h3 { font-size: 13px; }</style>
