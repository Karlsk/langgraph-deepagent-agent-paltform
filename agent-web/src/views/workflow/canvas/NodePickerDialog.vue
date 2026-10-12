<script setup lang="ts">
import { computed, ref } from 'vue'
import type { WorkflowNodeType } from '@/api/workflow'
import { PALETTE_CATEGORIES, PALETTE_ITEMS } from './nodeCatalog'

const emit = defineEmits<{ pick: [payload: { type: WorkflowNodeType; position: { x: number; y: number } }] }>()

const visible = ref(false)
const search = ref('')
const position = ref({ x: 0, y: 0 })

const filtered = computed(() => {
  const term = search.value.trim().toLowerCase()
  if (!term) return PALETTE_ITEMS
  return PALETTE_ITEMS.filter(item =>
    item.label.toLowerCase().includes(term)
    || item.type.toLowerCase().includes(term)
    || item.keywords.some(keyword => keyword.toLowerCase().includes(term)),
  )
})
const grouped = computed(() => PALETTE_CATEGORIES
  .map(category => ({ category, items: filtered.value.filter(item => item.category === category.id) }))
  .filter(group => group.items.length))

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
  const payload = { type, position: { ...position.value } }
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
        <p v-if="!grouped.length" class="node-picker__empty" data-testid="node-picker-empty">无匹配节点</p>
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
.node-picker__icon { font-size: 18px; }
.node-picker__meta { display: flex; flex-direction: column; min-width: 0; }
.node-picker__meta strong { font-size: 13px; color: var(--color-text-primary); }
.node-picker__meta small { overflow: hidden; font-size: 12px; color: var(--color-text-tertiary); text-overflow: ellipsis; white-space: nowrap; }
.node-picker__empty { margin: 0; font-size: 13px; color: var(--color-text-tertiary); text-align: center; }
</style>
