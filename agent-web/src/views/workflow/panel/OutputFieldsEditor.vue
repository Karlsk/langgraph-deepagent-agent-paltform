<script setup lang="ts">
import { useNodeDescriptorContext } from '@/composables/useNodeDescriptors'
import { computed, watch } from 'vue'
import VariablePickerV2 from './VariablePickerV2.vue'
import { inspectOutputField, type OutputFieldVerdict } from '@/workflow/v2Outputs'
import type { OutputFieldDraftDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

const descriptors = useNodeDescriptorContext()
const props = withDefaults(defineProps<{
  definition: WorkflowDefinitionV2DTO
  catalog: VariableCatalogDTO | null
  fields: OutputFieldDraftDTO[]
  conflicts?: ReadonlySet<string>
  readonly?: boolean
}>(), { conflicts: () => new Set<string>(), readonly: false })

const emit = defineEmits<{ 'update:fields': [value: OutputFieldDraftDTO[]]; 'draft-validity': [invalid: boolean]; 'semantic-validity': [invalid: boolean] }>()

const verdicts = computed<OutputFieldVerdict[]>(() => props.fields
  .map(field => inspectOutputField(field, props.definition, props.catalog, props.conflicts, descriptors.value)))
/** required 的唯一真源是 definition.outputs；这里只读展示，不提供编辑（降级会改变发布门结论）。 */
const requiredKeys = computed(() => new Set(props.definition.outputs.filter(field => field.required).map(field => field.key)))

watch(verdicts, (list) => {
  // Typed rows are already in the document. Semantic errors block save, not editing.
  emit('draft-validity', false)
  emit('semantic-validity', list.some(verdict => verdict.issues.some(issue => issue.level === 'error')))
}, { immediate: true })

function replace(index: number, patch: Partial<OutputFieldDraftDTO>): void {
  if (props.readonly) return
  emit('update:fields', props.fields.map((field, position) => position === index ? { ...field, ...patch } : field))
}
function refFromSelection(value: { ref: string[] } | string): string[] | null {
  if (typeof value !== 'string') return value.ref
  const template = value.match(/^\$\{(.+)\}$/)
  return template ? template[1].split('.') : null
}
/** 节点输出引用取契约顶层键（子路径也取顶层），其余引用取末段。 */
function keyFromRef(ref: string[]): string | null {
  if (ref.length === 0) return null
  return ref[0] === 'nodes' && ref[2] === 'outputs' && ref.length >= 4 ? ref[3] : ref[ref.length - 1]
}
function onSelect(index: number, value: { ref: string[] } | string): void {
  const ref = refFromSelection(value)
  if (!ref) return
  const field = props.fields[index]
  // 名称留空时直接采用引用的键：运行期按同名键投影，任何别的名字都不会被采纳。
  replace(index, { ref, key: field.key.trim() ? field.key : keyFromRef(ref) ?? field.key })
}
function add(): void {
  if (props.readonly) return
  emit('update:fields', [...props.fields, { key: '', ref: null, description: '' }])
}
function remove(index: number): void {
  if (props.readonly) return
  emit('update:fields', props.fields.filter((_, position) => position !== index))
}
</script>

<template>
  <div class="output-fields" data-testid="output-fields-editor">
    <div v-for="(field, index) in fields" :key="index" class="output-fields__row">
      <label>名称
        <input
          :data-testid="`output-field-${index}-key`"
          :value="field.key"
          :disabled="readonly"
          @change="replace(index, { key: ($event.target as HTMLInputElement).value })"
        />
      </label>
      <span class="output-fields__type" :data-testid="`output-field-${index}-type`">
        {{ verdicts[index].type }}<template v-if="verdicts[index].source"> · 来自 {{ verdicts[index].source }}</template><template v-else> · 未命中契约</template>
      </span>
      <span v-if="requiredKeys.has(field.key.trim())" class="output-fields__badge" :data-testid="`output-field-${index}-required`">必填（继承自 definition.outputs）</span>
      <label>说明
        <input
          :data-testid="`output-field-${index}-description`"
          :value="field.description"
          :disabled="readonly"
          @change="replace(index, { description: ($event.target as HTMLInputElement).value })"
        />
      </label>
      <div class="output-fields__ref">
        <code :data-testid="`output-field-${index}-ref`">{{ field.ref ? '${' + field.ref.join('.') + '}' : '未选择引用' }}</code>
        <button
          v-if="!readonly && field.ref"
          type="button"
          class="app-btn app-btn--secondary"
          :data-testid="`output-field-${index}-clear`"
          @click="replace(index, { ref: null })"
        >清除引用</button>
        <button
          v-if="!readonly && verdicts[index].refKey && verdicts[index].refKey !== field.key.trim()"
          type="button"
          class="app-btn app-btn--secondary"
          :data-testid="`output-field-${index}-fill`"
          @click="replace(index, { key: verdicts[index].refKey! })"
        >用 {{ verdicts[index].refKey }} 填充名称</button>
      </div>
      <VariablePickerV2 :definition="definition" :catalog="catalog" :readonly="readonly" @select="onSelect(index, $event)" />
      <p
        v-for="issue in verdicts[index].issues"
        :key="issue.code"
        class="output-fields__issue"
        :class="issue.level === 'error' ? 'output-fields__issue--error' : 'output-fields__issue--warning'"
        :role="issue.level === 'error' ? 'alert' : undefined"
        :data-testid="`output-field-${index}-issue-${issue.code}`"
      >{{ issue.hint }}</p>
      <button
        v-if="!readonly"
        type="button"
        class="app-btn app-btn--danger"
        :data-testid="`output-field-${index}-remove`"
        @click="remove(index)"
      >删除字段</button>
    </div>
    <button v-if="!readonly" type="button" class="app-btn app-btn--secondary" data-testid="output-field-add" @click="add">添加字段</button>
  </div>
</template>

<style scoped>
.output-fields { display: flex; flex-direction: column; gap: 8px; }
.output-fields__row { display: flex; flex-wrap: wrap; align-items: flex-end; gap: 8px; padding: 8px 0; border-bottom: 1px solid var(--color-border-default); }
.output-fields label { display: flex; flex-direction: column; gap: 3px; font-size: 12px; }
.output-fields__type { padding: 2px 8px; border-radius: var(--radius-md); background: var(--color-bg-muted); font-family: monospace; font-size: 12px; color: var(--color-text-secondary); }
.output-fields__badge { font-size: 11px; color: var(--color-text-tertiary); }
.output-fields__ref { display: flex; align-items: center; gap: 8px; font-size: 12px; }
.output-fields__issue { margin: 0; width: 100%; font-size: 12px; }
.output-fields__issue--warning { color: var(--color-warning-600); }
.output-fields__issue--error { color: var(--color-danger-600); }
</style>
