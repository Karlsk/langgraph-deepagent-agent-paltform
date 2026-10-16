<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import type { ConditionTreeDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { nodeLabelOf } from '@/workflow/labels'
import BoundValueField from './BoundValueField.vue'
import { WORKFLOW_FIELD_CONTEXT } from '@/workflow/fieldDrafts'
import type { VariableConsumerDTO } from '@/workflow/variableCandidates'
import ConditionTreeEditor from './ConditionTreeEditor.vue'
const props = withDefaults(defineProps<{ config: Record<string, unknown>; nodeKey?: string; definition?: WorkflowDefinitionV2DTO; readonly?: boolean }>(), { readonly: false })
const emit = defineEmits<{ 'update:config': [value: Record<string, unknown>]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const errors = ref<Record<string, boolean>>({})
function validity(key: string, invalid: boolean): void { errors.value[key] = invalid; emit('draft-validity', Object.values(errors.value).some(Boolean)) }
const configConflict = computed(() => (props.config.items != null) === (props.config.while != null) || (props.config.parallel === true && (props.config.while != null || props.config.exit_when != null || props.config.check_before_first === true)))
const body = computed(() => Array.isArray(props.config.body) ? props.config.body.filter((key): key is string => typeof key === 'string') : [])
const context = inject(WORKFLOW_FIELD_CONTEXT, null)
const definition = computed(() => props.definition ?? context?.definition.value)
const nodeKey = computed(() => props.nodeKey ?? context?.nodeKey.value ?? '$loop')
const mode = computed(() => props.config.items != null ? 'foreach' : props.config.while != null ? 'while' : '')
const pendingMode = ref('')
const invalid = computed(() => Object.values(errors.value).some(Boolean))
function consumer(field: string): VariableConsumerDTO | null {
  const index = definition.value?.nodes.findIndex(node => node.key === nodeKey.value) ?? -1
  return index < 0 ? null : { node_key: nodeKey.value, field_path: ['nodes', String(index), 'config', field], phase: field === 'items' ? 'input' : props.config.check_before_first === true ? 'loop-condition-initial' : 'loop-condition-late', binding_mode: 'ref' }
}
function field(key: string, value: unknown, clear = false): void {
  if (props.readonly) return
  const next = { ...props.config }; if (clear) delete next[key]; else next[key] = value
  emit('draft-change'); emit('update:config', next)
}
function applyMode(): void {
  if (props.readonly || invalid.value || !pendingMode.value || pendingMode.value === mode.value) return
  const next = { ...props.config }
  if (pendingMode.value === 'while') {
    delete next.items
    next.while ??= { op: 'truthy', left: true, right: null }
    next.max_iterations ??= 100
  } else { delete next.while; next.items ??= [] }
  emit('draft-change'); emit('update:config', next); pendingMode.value = ''
}
const otherMembers = computed(() => new Set(props.definition?.nodes.filter(n => n.type === 'loop' && n.key !== props.nodeKey).flatMap(n => Array.isArray(n.config.body) ? n.config.body : []) ?? []))
function patch(value: Record<string, unknown>): void { if (!props.readonly) { emit('draft-change'); emit('update:config', { ...props.config, ...value }) } }
function member(key: string, event: Event): void { const input = event.target as HTMLInputElement; const checked = input.checked; input.checked = body.value.includes(key); patch({ body: checked ? [...body.value, key] : body.value.filter(k => k !== key) }) }
</script>
<template>
  <div class="loop-node-form">
    <p v-if="configConflict" data-testid="loop-config-issue" role="alert">LOOP_CONFIG_INVALID：驱动需 items / while 二选一；并行不支持 while / exit_when / 首次检查，请修正后预检。</p>
    <p>items / while 二选一。空 items 或首次检查不满足可零轮，collected = []。默认先执行一轮再检查 while / exit_when。</p>
    <label>循环模式 <select data-testid="loop-mode" :value="pendingMode || mode" :disabled="readonly || invalid" @change="pendingMode = ($event.target as HTMLSelectElement).value"><option value="" disabled>选择驱动方式</option><option value="foreach">遍历集合（foreach）</option><option value="while">条件循环（while）</option></select></label>
    <div v-if="pendingMode && pendingMode !== mode" data-testid="loop-mode-impact"><p>应用后将替换 {{ pendingMode === 'while' ? 'items' : 'while' }} 驱动值：{{ JSON.stringify(pendingMode === 'while' ? config.items : config.while) }}。其他条件和并行策略保留，冲突需手动修正；while 默认上限为 100。</p><button type="button" class="app-btn app-btn--secondary" data-testid="loop-mode-apply" :disabled="readonly || invalid" @click="applyMode">应用模式切换</button><button type="button" class="app-btn app-btn--secondary" @click="pendingMode = ''">取消切换</button></div>
    <fieldset :disabled="readonly"><legend>显式 body 成员（执行顺序由边决定）</legend>
      <label v-for="node in definition?.nodes.filter(n => n.key !== nodeKey) ?? []" :key="node.key"><input :data-testid="`loop-member-${node.key}`" type="checkbox" :checked="body.includes(node.key)" :disabled="readonly || (!body.includes(node.key) && (node.type === 'loop' || node.type === 'output' || otherMembers.has(node.key)))" @change="member(node.key, $event)" />{{ node.name || node.key }}{{ node.type === 'loop' ? ' · 禁止嵌套 loop' : node.type === 'output' ? ' · 结果节点须在循环外' : otherMembers.has(node.key) ? ' · 其他 loop 成员' : '' }}</label>
      <p>成员：{{ body.map(key => nodeLabelOf(props.definition, key)).join(', ') || '未选择' }}</p>
      <p>body 需唯一入口和共同末节点的条件 DAG，多成员必须显式连边；禁止 body fan-out、内部回边、跨边界到 END。画布位置不改变成员。</p>
    </fieldset>
    <BoundValueField v-if="mode !== 'while' || config.items != null" :model-value="config.items" type="list" title="遍历集合" test-id="config-items" :field-path="['config', 'items']" :consumer="consumer('items')" :definition="definition" :supports-template="false" :readonly="readonly" @update:model-value="field('items', $event)" @clear="field('items', undefined, true)" @draft-validity="validity('items', $event)" @draft-change="emit('draft-change')" />
    <BoundValueField v-for="key in ['max_iterations', 'max_concurrency']" :key="key" :model-value="config[key]" type="int" :title="key === 'max_iterations' ? '最大循环轮数' : '最大并发实例数'" :test-id="`config-${key}`" :field-path="['config', key]" :supports-ref="false" :supports-template="false" :readonly="readonly" @update:model-value="field(key, $event)" @clear="field(key, undefined, true)" @draft-validity="validity(key, $event)" @draft-change="emit('draft-change')" />
    <label>while <ConditionTreeEditor :field-path="['config', 'while']" :consumer="consumer('while')" :definition="definition" :model-value="(config.while as ConditionTreeDTO | null) ?? null" :readonly="readonly || (config.while == null && (config.parallel === true || config.items != null))" @update:model-value="patch({ while: $event })" @draft-validity="validity('while', $event)" @draft-change="emit('draft-change')" /></label>
    <label>exit_when <ConditionTreeEditor :field-path="['config', 'exit_when']" :consumer="consumer('exit_when')" :definition="definition" :model-value="(config.exit_when as ConditionTreeDTO | null) ?? null" :readonly="readonly || (config.parallel === true && config.exit_when == null)" @update:model-value="patch({ exit_when: $event })" @draft-validity="validity('exit', $event)" @draft-change="emit('draft-change')" /></label>
    <fieldset :disabled="readonly"><label v-for="key in ['check_before_first', 'parallel', 'raise_on_max']" :key="key"><input :data-testid="`loop-${key}`" type="checkbox" :checked="config[key] === true" :disabled="readonly || (config[key] !== true && (key === 'parallel' ? config.while != null || config.exit_when != null || config.check_before_first === true : key === 'check_before_first' && config.parallel === true))" @change="patch({ [key]: ($event.target as HTMLInputElement).checked })" />{{ key }}</label></fieldset>
    <p>parallel 仅 foreach，不能配 while / exit_when / check_before_first。max_concurrency 限制并发实例；达到 max_iterations 默认告警退出，raise_on_max 才报错。首次检查只能引用 body 外已存在值。</p>
  </div>
</template>
<style scoped>fieldset { min-width: 0; border: 1px solid var(--color-border-default); } p { font-size: 12px; } label { display: block; }</style>
