<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { ConditionOpDTO, ConditionTreeDTO } from '@/workflow/v2Model'
const props = withDefaults(defineProps<{ modelValue: ConditionTreeDTO | null; readonly?: boolean }>(), { readonly: false })
const emit = defineEmits<{ 'update:modelValue': [value: ConditionTreeDTO | null]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const ops: ConditionOpDTO[] = ['eq', 'ne', 'contains', 'not_contains', 'gt', 'ge', 'lt', 'le', 'is_empty', 'not_empty', 'truthy', 'in', 'not_in']
const op = ref<ConditionOpDTO | ''>('')
const left = ref('null')
const right = ref('null')
const invalid = ref(false)
const unary = computed(() => ['is_empty', 'not_empty', 'truthy'].includes(op.value))
watch(() => props.modelValue, value => {
  if (invalid.value) return
  op.value = value?.op ?? ''
  left.value = JSON.stringify(value?.left ?? null, null, 2)
  right.value = JSON.stringify(value?.right ?? null, null, 2)
}, { immediate: true })
function update(): void {
  if (props.readonly) return
  emit('draft-change')
  try {
    const condition = op.value ? { op: op.value, left: JSON.parse(left.value), right: unary.value ? null : JSON.parse(right.value) } : null
    invalid.value = false
    emit('update:modelValue', condition)
  } catch { invalid.value = true }
  emit('draft-validity', invalid.value)
}
</script>
<template>
  <fieldset :disabled="readonly">
    <label>条件运算 <select v-model="op" data-testid="condition-op" @change="update"><option value="">无条件</option><option v-for="item in ops" :key="item" :value="item">{{ item }}</option></select></label>
    <template v-if="op">
      <label>left · JSON 值 / ref / 模板 <textarea v-model="left" data-testid="condition-left" @input="update" /></label>
      <label v-if="!unary">right · JSON 值 <textarea v-model="right" data-testid="condition-right" @input="update" /></label>
      <p v-else>一元条件 right = null</p>
    </template>
    <p v-if="invalid" role="alert">请输入有效 JSON；草稿已保留。</p>
  </fieldset>
</template>
<style scoped>label { display: flex; flex-direction: column; } textarea { font-family: monospace; } fieldset { min-width: 0; border: 1px solid var(--color-border-default); }</style>
