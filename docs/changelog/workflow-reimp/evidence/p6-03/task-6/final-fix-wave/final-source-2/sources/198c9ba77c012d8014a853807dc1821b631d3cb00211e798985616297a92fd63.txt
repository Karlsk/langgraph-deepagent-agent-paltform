<script setup lang="ts">
import type { VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import LlmNodeForm from './LlmNodeForm.vue'
withDefaults(defineProps<{ config: Record<string, unknown>; inputs?: Record<string, unknown>; readonly?: boolean; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null }>(), { inputs: () => ({}), readonly: false, catalog: null })
const emit = defineEmits<{ 'update:config': [value: Record<string, unknown>]; 'update:inputs': [value: Record<string, unknown>]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
</script>
<template>
  <div class="react-node-form">
    <p>消息和 tools 使用 inputs 值语法；mcp_servers 与 max_iterations 为静态 config。</p>
    <LlmNodeForm node-type="react" :config="config" :inputs="inputs" :readonly="readonly" :definition="definition" :catalog="catalog" @update:config="emit('update:config', $event)" @update:inputs="emit('update:inputs', $event)" @draft-validity="emit('draft-validity', $event)" @draft-change="emit('draft-change')" />
  </div>
</template>
