<script setup lang="ts">
import { useNodeDescriptorContext } from '@/composables/useNodeDescriptors'
import { computed, ref, watch } from 'vue'
import type { CatalogEntryDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { catalogEntries } from '@/workflow/v2Catalog'
import { refLabelOf } from '@/workflow/labels'
const descriptors = useNodeDescriptorContext()
const props = withDefaults(defineProps<{ definition: WorkflowDefinitionV2DTO; catalog: VariableCatalogDTO | null; readonly?: boolean }>(), { readonly: false })
const emit = defineEmits<{ select: [value: { ref: string[] } | string] }>()
const selected = ref('')
const entries = computed<CatalogEntryDTO[]>(() => catalogEntries(props.definition, props.catalog, descriptors.value))
const templateAllowed = computed(() => entries.value.find(entry => JSON.stringify(entry.path) === selected.value)?.path.every(segment => segment.length > 0 && !/[.{}]/.test(segment)) ?? false)
watch(entries, () => { selected.value = '' })
function insert(template: boolean): void {
  if (props.readonly) return
  const entry = entries.value.find(item => JSON.stringify(item.path) === selected.value)
  if (!entry || (template && !templateAllowed.value)) return
  emit('select', template ? '${' + entry.path.join('.') + '}' : { ref: [...entry.path] })
}
</script>
<template>
  <div class="variable-picker-v2">
    <p>{{ catalog ? '权威变量目录（服务端）' : '暂定变量候选（当前草稿，尚未预检）' }}；引用可见性与类型仍由后端校验。</p>
    <select data-testid="variable-path" v-model="selected" :disabled="readonly" aria-label="变量路径">
      <option value="">选择变量</option>
      <option v-for="entry in entries" :key="JSON.stringify(entry.path)" :value="JSON.stringify(entry.path)">{{ refLabelOf(definition, entry.path) }} · {{ entry.type }} {{ entry.description }}</option>
    </select>
    <button data-testid="insert-ref" class="app-btn app-btn--secondary" type="button" :disabled="readonly || !selected" @click="insert(false)">插入 ref</button>
    <button data-testid="insert-template" class="app-btn app-btn--secondary" type="button" :disabled="readonly || !selected || !templateAllowed" @click="insert(true)">插入模板</button>
  </div>
</template>
<style scoped>
.variable-picker-v2 p { font-size: 12px; color: var(--color-text-secondary); }
.variable-picker-v2 select { max-width: 100%; }
</style>
