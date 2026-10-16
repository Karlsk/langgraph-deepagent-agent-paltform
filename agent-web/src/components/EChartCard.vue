<script setup lang="ts">
/**
 * 折线图卡片：封装 echarts 的 init / setOption / resize / dispose 生命周期。
 *
 * 配色读取 design tokens 的 CSS 变量而不是硬编码色值；令牌缺失（如测试环境未加载
 * 样式表）时回落到 echarts 默认主题，图表依旧可用。
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useTheme } from '@/composables/useTheme'
import * as echarts from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([LineChart, GridComponent, TooltipComponent, CanvasRenderer])

const props = defineProps<{
  title: string
  unit: string
  labels: string[]
  values: number[]
  total: number
}>()

const host = ref<HTMLDivElement | null>(null)
let chart: echarts.ECharts | null = null
const { theme } = useTheme()

function token(name: string): string | undefined {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  return value === '' ? undefined : value
}

function buildOption(): Record<string, unknown> {
  const line = token('--color-primary-500')
  const grid = token('--color-border-default')
  const label = token('--color-text-tertiary')
  return {
    color: line === undefined ? undefined : [line],
    grid: { left: 4, right: 8, top: 10, bottom: 0, containLabel: true },
    tooltip: { trigger: 'axis', backgroundColor: token('--color-bg-raised'), borderColor: grid, textStyle: { color: token('--color-text-primary') } },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: props.labels,
      axisLine: { lineStyle: { color: grid } },
      axisLabel: { color: label, fontSize: 10 },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      splitLine: { lineStyle: { color: grid } },
      axisLabel: { color: label, fontSize: 10 },
    },
    series: [
      {
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: props.values,
        lineStyle: { width: 2 },
        areaStyle: { opacity: 0.14 },
      },
    ],
  }
}

function resize(): void {
  chart?.resize()
}

onMounted(() => {
  if (host.value === null) return
  chart = echarts.init(host.value)
  chart.setOption(buildOption())
  window.addEventListener('resize', resize)
})

watch(
  () => [props.labels, props.values, theme.value],
  () => chart?.setOption(buildOption()),
)

onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  chart?.dispose()
  chart = null
})
</script>

<template>
  <section class="echart-card">
    <header class="echart-card__head">
      <h3 class="echart-card__title">{{ title }}</h3>
      <p class="echart-card__total">
        <strong data-testid="echart-total">{{ total }}</strong>
        <span class="echart-card__unit">{{ unit }}</span>
      </p>
    </header>
    <div
      ref="host"
      class="echart-card__canvas"
      data-testid="echart-canvas"
      role="img"
      :aria-label="`${title}趋势图`"
    />
    <p v-if="!labels.length" class="echart-card__empty" data-testid="echart-empty">暂无数据</p>
  </section>
</template>

<style scoped>
.echart-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px 16px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-lg);
  background: var(--color-bg-surface);
  box-shadow: var(--shadow-sm);
}
.echart-card__head { display: flex; align-items: baseline; gap: 8px; }
.echart-card__title {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 500;
}
.echart-card__total { display: flex; align-items: baseline; gap: 4px; margin: 0; }
.echart-card__total strong {
  color: var(--color-text-primary);
  font-family: var(--app-font-display);
  font-size: 20px;
  font-weight: 600;
}
.echart-card__unit { color: var(--color-text-tertiary); font-size: 12px; }
.echart-card__canvas { width: 100%; height: 168px; }
.echart-card__empty {
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: 12px;
  text-align: center;
}
</style>
