<script setup lang="ts">
import type { VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import NodePortsFormV2 from './NodePortsFormV2.vue'
withDefaults(defineProps<{ config: Record<string, unknown>; inputs?: Record<string, unknown>; readonly?: boolean; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null }>(), { inputs: () => ({}), readonly: false, catalog: null })
const emit = defineEmits<{ 'update:config': [value: Record<string, unknown>]; 'update:inputs': [value: Record<string, unknown>]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
</script>
<template>
  <div class="python-node-form">
    <p>同步 def main(...) 的形参必须与 inputs 一致，返回 dict；outputs 必须显式声明。沙箱可用 json / datetime / functools 等白名单 import，拒绝 os / socket、文件与网络访问；有超时与内存限制，服务端 422 为最终校验。</p>
    <NodePortsFormV2 type="python" :config="config" :inputs="inputs" :readonly="readonly" :definition="definition" :catalog="catalog" @update:config="emit('update:config', $event)" @update:inputs="emit('update:inputs', $event)" @draft-validity="emit('draft-validity', $event)" @draft-change="emit('draft-change')" />
  </div>
</template>
