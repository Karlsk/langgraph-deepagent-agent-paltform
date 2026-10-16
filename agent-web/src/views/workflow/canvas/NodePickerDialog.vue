<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { WorkflowNodeType } from '@/api/workflow'
import {
  OUTPUT_PALETTE_ITEM, OUTPUT_PICKER_DISABLED_HINT, PALETTE_CATEGORIES, PALETTE_ITEMS, type NodePickerPick,
} from './nodeCatalog'

const props = withDefaults(defineProps<{ workflowKind: 'chat' | 'task'; typesReady?: boolean; availableTypes?: string[] }>(), { typesReady: true })
const emit = defineEmits<{ pick: [payload: NodePickerPick]; 'visibility-change': [visible: boolean] }>()

const visible = ref(false)
watch(visible, value => emit('visibility-change', value), { flush: 'sync' })
const search = ref('')
const position = ref({ x: 0, y: 0 })

function matches(term: string, label: string, keywords: string[], extra = ''): boolean {
  if (!term) return true
  return label.toLowerCase().includes(term) || extra.includes(term) || keywords.some(keyword => keyword.toLowerCase().includes(term))
}
const term = computed(() => search.value.trim().toLowerCase())
const filtered = computed(() => PALETTE_ITEMS.filter(item => matches(term.value, item.label, item.keywords, item.type.toLowerCase())))
const grouped = computed(() => PALETTE_CATEGORIES
  .filter(category => category.id !== 'io')
  .map(category => ({ category, items: filtered.value.filter(item => item.category === category.id) }))
  .filter(group => group.items.length))
const outputVisible = computed(() => matches(term.value, OUTPUT_PALETTE_ITEM.label, OUTPUT_PALETTE_ITEM.keywords))
const outputDisabled = computed(() => props.workflowKind === 'chat' || !props.typesReady || (props.availableTypes && !props.availableTypes.includes('output')))

function open(next: { x: number; y: number }): void {
  position.value = { ...next }
  search.value = ''
  visible.value = true
}
function close(): void {
  visible.value = false
  search.value = ''
}
function onDialogInput(value: unknown): void {
  if (value !== true) close()
}
function onPick(type: WorkflowNodeType): void {
  if (!props.typesReady || (props.availableTypes && !props.availableTypes.includes(type))) return
  const payload: NodePickerPick = { kind: 'node', type, position: { ...position.value } }
  close()
  emit('pick', payload)
}
function onPickOutput(): void {
  if (outputDisabled.value) return
  const payload: NodePickerPick = { kind: 'output', position: { ...position.value } }
  close()
  emit('pick', payload)
}
defineExpose({ open, close })
</script>

<template>
  <el-dialog
    :model-value="visible"
    title="添加节点"
    width="640px"
    :close-on-click-modal="true"
    @update:model-value="onDialogInput"
  >
    <div class="node-picker" data-testid="node-picker-dialog">
      <input
        v-model="search"
        class="node-picker__search"
        type="search"
        data-testid="node-picker-search"
        placeholder="搜索节点类型（支持中英文）"
      />
      <div class="node-picker__body">
        <section v-for="group in grouped" :key="group.category.id" class="node-picker__group">
          <h3 class="node-picker__category" :data-testid="`node-picker-category-${group.category.id}`">{{ group.category.label }}</h3>
          <div class="node-picker__grid">
            <button
              v-for="item in group.items"
              :key="item.type"
              type="button"
              class="node-picker__item"
              :data-testid="`node-picker-item-${item.type}`"
              :disabled="!typesReady || (availableTypes && !availableTypes.includes(item.type))"
              @click="onPick(item.type)"
            >
              <span class="node-picker__icon">{{ item.icon }}</span>
              <span class="node-picker__meta">
                <strong>{{ item.label }}</strong>
                <small>{{ item.description }}</small>
              </span>
            </button>
          </div>
        </section>
        <section v-if="outputVisible" class="node-picker__group">
          <h3 class="node-picker__category" data-testid="node-picker-category-io">输入输出</h3>
          <div class="node-picker__grid">
            <button
              type="button"
              class="node-picker__item"
              :disabled="outputDisabled"
              :title="outputDisabled ? OUTPUT_PICKER_DISABLED_HINT : undefined"
              data-testid="node-picker-item-output"
              @click="onPickOutput"
            >
              <span class="node-picker__icon">{{ OUTPUT_PALETTE_ITEM.icon }}</span>
              <span class="node-picker__meta">
                <strong>{{ OUTPUT_PALETTE_ITEM.label }}</strong>
                <small>{{ outputDisabled ? OUTPUT_PICKER_DISABLED_HINT : OUTPUT_PALETTE_ITEM.description }}</small>
              </span>
            </button>
          </div>
        </section>
        <p v-if="!grouped.length && !outputVisible" class="node-picker__empty" data-testid="node-picker-empty">无匹配节点</p>
      </div>
    </div>
    <template #footer>
      <button type="button" class="app-btn app-btn--secondary" data-testid="node-picker-cancel" @click="close()">取消</button>
    </template>
  </el-dialog>
</template>

<style scoped>
.node-picker { display: flex; flex-direction: column; gap: 12px; }
.node-picker__search {
  padding: 8px 12px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  font-size: 13px;
}
.node-picker__body { max-height: 420px; overflow-y: auto; display: flex; flex-direction: column; gap: 16px; }
.node-picker__category { margin: 0 0 8px; font-size: 12px; color: var(--color-text-tertiary); }
.node-picker__grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
.node-picker__item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  cursor: pointer;
  text-align: left;
}
.node-picker__item:hover { border-color: var(--color-primary-500); background: var(--color-primary-50); }
.node-picker__item:disabled { cursor: not-allowed; opacity: 0.55; }
.node-picker__item:disabled:hover { border-color: var(--color-border-default); background: var(--color-bg-surface); }
.node-picker__icon { font-size: 18px; }
.node-picker__meta { display: flex; flex-direction: column; min-width: 0; }
.node-picker__meta strong { font-size: 13px; color: var(--color-text-primary); }
.node-picker__meta small { overflow: hidden; font-size: 12px; color: var(--color-text-tertiary); text-overflow: ellipsis; white-space: nowrap; }
.node-picker__empty { margin: 0; font-size: 13px; color: var(--color-text-tertiary); text-align: center; }
</style>
