<script setup lang="ts">
import { computed, ref } from 'vue'
import type { VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { useNodeDescriptorContext } from '@/composables/useNodeDescriptors'
import { createNodeDefaults } from '@/workflow/nodeDescriptors'
import NodeValueFieldsV2 from './NodeValueFieldsV2.vue'
const props = withDefaults(defineProps<{
  type: string; config: Record<string, unknown>; inputs?: Record<string, unknown>; readonly?: boolean;
  definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null; omitConfigKeys?: string[];
}>(), { inputs: () => ({}), readonly: false, catalog: null, omitConfigKeys: () => [] })
const emit = defineEmits<{ 'update:config': [value: Record<string, unknown>]; 'update:inputs': [value: Record<string, unknown>]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const descriptors = useNodeDescriptorContext()
const descriptor = computed(() => descriptors.value?.node_types.find(item => item.type === props.type))
const defaults = computed(() => descriptor.value ? createNodeDefaults(props.type, descriptor.value) : { config: {}, inputs: {} })
const errors = ref<Record<string, boolean>>({})
function validity(section: string, invalid: boolean): void { errors.value[section] = invalid; emit('draft-validity', Object.values(errors.value).some(Boolean)) }
const inputKeys = computed(() => props.type === 'http' ? ['url', 'method', 'headers', 'body', 'params', 'query'] : props.type === 'python' ? [] : ['system_prompt', 'user_prompt', 'messages', ...(props.type === 'react' ? ['tools'] : [])])
const config = computed(() => Object.fromEntries(Object.entries(props.config).filter(([key]) => !props.omitConfigKeys.includes(key))))
const configKeys = computed(() => Object.keys({ ...defaults.value.config, ...props.config }).filter(key => !props.omitConfigKeys.includes(key)))
function updateConfig(value: Record<string, unknown>): void {
  emit('update:config', { ...Object.fromEntries(Object.entries(props.config).filter(([key]) => props.omitConfigKeys.includes(key))), ...value })
}
</script>
<template>
  <div>
    <NodeValueFieldsV2 :model-value="inputs" :keys="inputKeys" section="inputs" :node-type="type" :defaults="defaults.inputs" :dynamic="type === 'python'" :readonly="readonly" :definition="definition" :catalog="catalog" @update:model-value="emit('update:inputs', $event)" @draft-validity="validity('inputs', $event)" @draft-change="emit('draft-change')" />
    <NodeValueFieldsV2 :model-value="config" :keys="configKeys" section="config" :node-type="type" :defaults="defaults.config" :readonly="readonly" @update:model-value="updateConfig" @draft-validity="validity('config', $event)" @draft-change="emit('draft-change')" />
  </div>
</template>
