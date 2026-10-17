<script lang="ts">
/** 表格列配置：slot 存在时以同名具名作用域插槽自定义单元格 */
export interface TableColumnConfig {
  label: string
  prop: string
  width?: string | number
  slot?: string
}
</script>

<script setup lang="ts" generic="T">
import { ref } from 'vue'

import { usePagination } from '@/composables/usePagination'
import type { PageQuery, PageResult } from '@/types'

const props = withDefaults(
  defineProps<{
    columns: TableColumnConfig[]
    /** 分页契约先行：后端上真分页前，父组件可用 paginateLocal 包装裸列表 */
    api: (query: PageQuery) => Promise<PageResult<T>>
    pagination?: boolean
    /** 额外过滤条件（如 keyword），变化时重置到第一页并重新请求 */
    query?: Record<string, unknown>
    immediate?: boolean
    defaultPageSize?: number
  }>(),
  {
    pagination: true,
    query: undefined,
    immediate: true,
    defaultPageSize: 10,
  },
)

const requested = ref(false)
const { rows, page, pageSize, total, loading, error, setPage, setPageSize, refresh } = usePagination<T>({
  api: (query) => {
    requested.value = true
    return props.api(query)
  },
  query: () => props.query,
  pagination: () => props.pagination,
  immediate: props.immediate,
  defaultPageSize: props.defaultPageSize,
})

defineExpose({ refresh })
</script>

<template>
  <div class="web-agent-table" :aria-busy="loading">
    <p v-if="loading" class="web-agent-table__status" role="status">
      加载中…<span v-if="rows.length"> 当前保留上次成功结果。</span>
    </p>
    <div v-if="error" class="web-agent-table__error" role="alert">
      <span>列表加载失败，请重试。<template v-if="rows.length"> 当前保留上次成功结果。</template></span>
      <button type="button" class="app-btn app-btn--secondary" @click="refresh()">重试</button>
    </div>
    <el-table v-loading="loading" :data="rows">
      <template v-for="column in columns" :key="column.prop">
        <el-table-column
          v-if="column.slot"
          :label="column.label"
          :prop="column.prop"
          :width="column.width"
        >
          <template #default="{ row }">
            <slot :name="column.slot" :row="row" />
          </template>
        </el-table-column>
        <el-table-column
          v-else
          :label="column.label"
          :prop="column.prop"
          :width="column.width"
        />
      </template>
      <template #empty>
        <el-empty v-if="requested && !loading && !error" description="暂无数据" />
      </template>
    </el-table>
    <el-pagination
      v-if="pagination"
      class="web-agent-table__pagination"
      :current-page="page"
      :page-size="pageSize"
      :total="total"
      layout="total, sizes, prev, pager, next"
      @current-change="setPage"
      @size-change="setPageSize"
    />
  </div>
</template>

<style scoped>
.web-agent-table { min-width: 0; }
.web-agent-table__status { color: var(--color-text-secondary); font-size: 13px; }
.web-agent-table__error { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 12px; color: var(--color-danger-600); font-size: 13px; }
.web-agent-table__pagination {
  flex-wrap: wrap;
  row-gap: 8px;
  margin-top: 16px;
  justify-content: flex-end;
}
</style>
