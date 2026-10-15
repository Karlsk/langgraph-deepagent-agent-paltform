<script setup lang="ts">
import { computed, ref } from 'vue'
import type { ConditionTreeDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { nodeLabelOf } from '@/workflow/labels'
import NodeValueFieldsV2 from './NodeValueFieldsV2.vue'
import ConditionTreeEditor from './ConditionTreeEditor.vue'
const props = withDefaults(defineProps<{ config: Record<string, unknown>; nodeKey?: string; definition?: WorkflowDefinitionV2DTO; readonly?: boolean }>(), { readonly: false })
const emit = defineEmits<{ 'update:config': [value: Record<string, unknown>]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const errors = ref<Record<string, boolean>>({})
function validity(key: string, invalid: boolean): void { errors.value[key] = invalid; emit('draft-validity', Object.values(errors.value).some(Boolean)) }
const configConflict = computed(() => (props.config.items != null) === (props.config.while != null) || (props.config.parallel === true && (props.config.while != null || props.config.exit_when != null || props.config.check_before_first === true)))
const body = computed(() => Array.isArray(props.config.body) ? props.config.body.filter((key): key is string => typeof key === 'string') : [])
const fields = computed(() => Object.fromEntries(Object.entries(props.config).filter(([key]) => !['body', 'while', 'exit_when', 'parallel', 'check_before_first', 'raise_on_max'].includes(key))))
const otherMembers = computed(() => new Set(props.definition?.nodes.filter(n => n.type === 'loop' && n.key !== props.nodeKey).flatMap(n => Array.isArray(n.config.body) ? n.config.body : []) ?? []))
function patch(value: Record<string, unknown>): void { if (!props.readonly) { emit('draft-change'); emit('update:config', { ...props.config, ...value }) } }
function updateFields(value: Record<string, unknown>): void {
  if (props.readonly) return
  emit('draft-change')
  emit('update:config', { ...Object.fromEntries(Object.entries(props.config).filter(([key]) => ['body', 'while', 'exit_when', 'parallel', 'check_before_first', 'raise_on_max'].includes(key))), ...value })
}
function member(key: string, event: Event): void { patch({ body: (event.target as HTMLInputElement).checked ? [...body.value, key] : body.value.filter(k => k !== key) }) }
</script>
<template>
  <div class="loop-node-form">
    <p v-if="configConflict" data-testid="loop-config-issue" role="alert">LOOP_CONFIG_INVALID：驱动需 items / while 二选一；并行不支持 while / exit_when / 首次检查，请修正后预检。</p>
    <p>items / while 二选一。空 items 或首次检查不满足可零轮，collected = []。默认先执行一轮再检查 while / exit_when。</p>
    <fieldset :disabled="readonly"><legend>显式 body 成员（执行顺序由边决定）</legend>
      <label v-for="node in definition?.nodes.filter(n => n.key !== nodeKey) ?? []" :key="node.key"><input :data-testid="`loop-member-${node.key}`" type="checkbox" :checked="body.includes(node.key)" :disabled="readonly || (!body.includes(node.key) && (node.type === 'loop' || node.type === 'output' || otherMembers.has(node.key)))" @change="member(node.key, $event)" />{{ node.name || node.key }}{{ node.type === 'loop' ? ' · 禁止嵌套 loop' : node.type === 'output' ? ' · 结果节点须在循环外' : otherMembers.has(node.key) ? ' · 其他 loop 成员' : '' }}</label>
      <p>成员：{{ body.map(key => nodeLabelOf(props.definition, key)).join(', ') || '未选择' }}</p>
      <p>body 需唯一入口和共同末节点的条件 DAG，多成员必须显式连边；禁止 body fan-out、内部回边、跨边界到 END。画布位置不改变成员。</p>
    </fieldset>
    <NodeValueFieldsV2 :model-value="fields" :keys="['items', 'max_iterations', 'max_concurrency']" :defaults="{ items: null, max_iterations: 100, max_concurrency: 5 }" section="config" node-type="loop" :readonly="readonly" @update:model-value="updateFields" @draft-validity="validity('fields', $event)" @draft-change="emit('draft-change')" />
    <label>while <ConditionTreeEditor :field-path="['config', 'while']" :model-value="(config.while as ConditionTreeDTO | null) ?? null" :readonly="readonly" @update:model-value="patch({ while: $event })" @draft-validity="validity('while', $event)" @draft-change="emit('draft-change')" /></label>
    <label>exit_when <ConditionTreeEditor :field-path="['config', 'exit_when']" :model-value="(config.exit_when as ConditionTreeDTO | null) ?? null" :readonly="readonly" @update:model-value="patch({ exit_when: $event })" @draft-validity="validity('exit', $event)" @draft-change="emit('draft-change')" /></label>
    <fieldset :disabled="readonly"><label v-for="key in ['check_before_first', 'parallel', 'raise_on_max']" :key="key"><input :data-testid="`loop-${key}`" type="checkbox" :checked="config[key] === true" @change="patch({ [key]: ($event.target as HTMLInputElement).checked })" />{{ key }}</label></fieldset>
    <p>parallel 仅 foreach，不能配 while / exit_when / check_before_first。max_concurrency 限制并发实例；达到 max_iterations 默认告警退出，raise_on_max 才报错。首次检查只能引用 body 外已存在值。</p>
  </div>
</template>
<style scoped>fieldset { min-width: 0; border: 1px solid var(--color-border-default); } p { font-size: 12px; } label { display: block; }</style>
