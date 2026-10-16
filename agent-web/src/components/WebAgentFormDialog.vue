<script lang="ts">
/** 表单弹窗模式：open(data) 为编辑，open() 为新增 */
export type FormDialogMode = 'create' | 'edit'
</script>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import type { FormInstance, FormRules } from 'element-plus'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    title: string
    width?: string
    rules?: FormRules
  }>(),
  { width: '560px', rules: undefined },
)

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  submit: [data: Record<string, unknown>]
}>()

const formRef = ref<FormInstance>()
const formModel = reactive<Record<string, unknown>>({})
const submitting = ref(false)
const mode = ref<FormDialogMode>('create')
let snapshot: Record<string, unknown> = {}
let generation = 0

/** 深拷贝（表单数据均为可序列化纯数据），避免外部引用被意外修改 */
function deepCopy(source: Record<string, unknown>): Record<string, unknown> {
  return JSON.parse(JSON.stringify(source)) as Record<string, unknown>
}

/** 保持 reactive 引用稳定：先清空旧字段再写入新值 */
function assignModel(source: Record<string, unknown>): void {
  for (const key of Object.keys(formModel)) {
    delete formModel[key]
  }
  Object.assign(formModel, source)
}

/** 传 data 为编辑模式，不传为新增模式 */
function open(data?: Record<string, unknown>): void {
  generation++
  mode.value = data === undefined ? 'create' : 'edit'
  snapshot = data === undefined ? {} : deepCopy(data)
  assignModel(deepCopy(snapshot))
  submitting.value = false
  emit('update:modelValue', true)
  void nextTick(() => formRef.value?.clearValidate())
}

function updateVisible(value: boolean): void {
  if (!value) generation++
  emit('update:modelValue', value)
}

function close(): void {
  updateVisible(false)
}

/** 新一轮打开从首字段开始；正文独立滚动，不由 ElDialog 的根滚动复位覆盖。 */
function handleOpen(): void {
  void nextTick(() => {
    const body = formRef.value?.$el.parentElement as HTMLElement | undefined
    if (!body) return
    body.scrollTop = 0
    body.scrollLeft = 0
  })
}

/** 关闭时自动重置：恢复 open() 时的初始快照（新增模式为空） */
function handleClose(): void {
  generation++
  assignModel(deepCopy(snapshot))
  submitting.value = false
  formRef.value?.clearValidate()
}

async function handleConfirm(): Promise<void> {
  if (!formRef.value) {
    return
  }
  const request = generation
  try {
    await formRef.value.validate()
  } catch {
    // 校验失败不提交
    return
  }
  if (request !== generation || !props.modelValue) return
  emit('submit', { ...formModel })
}

function setSubmitting(value: boolean): void {
  submitting.value = value
}

/**
 * 向父组件暴露当前表单数据引用（reactive 对象），
 * 便于外部在 open() 之后对字段做受控 patch，如把 LLM 生成的草稿写入 body。
 * 直接返回 reactive 引用，避免每字段都加一对 emit 样板代码。
 */
function getForm(): Record<string, unknown> {
  return formModel
}

watch(() => props.modelValue, visible => { if (!visible) generation++ }, { flush: 'sync' })
onBeforeUnmount(() => { generation++ })

defineExpose({ open, close, setSubmitting, getForm })
</script>

<template>
  <el-dialog
    class="web-agent-form-dialog"
    :model-value="props.modelValue"
    :title="props.title"
    :width="props.width"
    append-to-body
    :close-on-click-modal="false"
    @update:model-value="updateVisible"
    @open="handleOpen"
    @close="handleClose"
  >
    <el-form ref="formRef" class="app-form" :model="formModel" :rules="props.rules" label-position="top">
      <slot :form="formModel" :mode="mode" />
    </el-form>
    <template #footer>
      <el-button class="app-btn app-btn--secondary" @click="close">取消</el-button>
      <el-button
        class="app-btn app-btn--primary"
        :loading="submitting"
        @click="handleConfirm"
      >
        确定
      </el-button>
    </template>
  </el-dialog>
</template>
