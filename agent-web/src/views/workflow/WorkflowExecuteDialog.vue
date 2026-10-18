<script setup lang="ts">
import { onBeforeUnmount, watch } from 'vue'
import { useWorkflowTaskRun, type WorkflowTaskRunController, type LiveTaskState } from '@/composables/useWorkflowTaskRun'
import type { WorkflowTaskResult } from '@/api/workflow'
import TaskRunView from './panel/TaskRunView.vue'
const props = defineProps<{ modelValue: boolean; workflowId: string; controller?: WorkflowTaskRunController; blocked?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean]; executed: [result: WorkflowTaskResult]; live: [state: LiveTaskState]; closed: [] }>()
const owned = props.controller ? null : useWorkflowTaskRun({ workflowId: () => props.workflowId, onExecuted: value => emit('executed', value), onLive: value => emit('live', value) })
const controller = props.controller ?? owned!
watch(() => [props.modelValue, props.workflowId] as const, ([visible]) => {
  if (visible) void controller.open()
  else if (owned) { owned.reset(); emit('closed') }
}, { immediate: true })
onBeforeUnmount(() => { if (owned) emit('closed') })
</script>
<template>
  <el-dialog :model-value="modelValue" title="Task 试运行" width="min(720px, calc(100vw - 32px))" @update:model-value="emit('update:modelValue', $event)">
    <TaskRunView :controller="controller" :blocked="blocked" :hide-continues="!owned" />
  </el-dialog>
</template>
