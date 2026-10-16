// @vitest-environment happy-dom
/**
 * EChartCard 测试：echarts 生命周期与 option 结构。
 *
 * mock `echarts/core` 与按需引入的图表/组件模块，只断言 init/setOption/resize/dispose
 * 的调用与 option 形状，不做真实 canvas 渲染。
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'

import EChartCard from '@/components/EChartCard.vue'
import { installTheme, useTheme } from '@/composables/useTheme'

enableAutoUnmount(afterEach)

const { coreMock } = vi.hoisted(() => ({
  coreMock: {
    use: vi.fn(),
    // A fresh stub per init(): cards mounted by earlier tests keep their window resize
    // listener, so a shared stub would accumulate calls across the whole file.
    init: vi.fn((_host: HTMLElement) => ({ setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() })),
  },
}))
vi.mock('echarts/core', () => coreMock)
vi.mock('echarts/charts', () => ({ LineChart: {} }))
vi.mock('echarts/components', () => ({ GridComponent: {}, TooltipComponent: {} }))
vi.mock('echarts/renderers', () => ({ CanvasRenderer: {} }))

interface ChartStub {
  setOption: ReturnType<typeof vi.fn>
  resize: ReturnType<typeof vi.fn>
  dispose: ReturnType<typeof vi.fn>
}

function chart(): ChartStub {
  return coreMock.init.mock.results.at(-1)?.value as ChartStub
}

const TOKENS: Record<string, string> = {
  '--color-primary-500': 'rgb(99, 91, 255)',
  '--color-border-default': 'rgb(226, 226, 232)',
  '--color-text-tertiary': 'rgb(140, 140, 150)',
}

function mountCard(props: Partial<InstanceType<typeof EChartCard>['$props']> = {}): VueWrapper {
  return mount(EChartCard, {
    props: { title: '运行次数', unit: '次', labels: ['09-25', '09-26'], values: [2, 3], total: 5, ...props },
  })
}

function lastOption(): Record<string, any> {
  return chart().setOption.mock.calls.at(-1)?.[0] as Record<string, any>
}

beforeEach(() => {
  vi.clearAllMocks()
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('EChartCard 渲染与生命周期', () => {
  it('展示标题、合计与单位，并挂载图表容器', () => {
    const wrapper = mountCard()

    expect(wrapper.get('.echart-card__title').text()).toBe('运行次数')
    expect(wrapper.get('[data-testid="echart-total"]').text()).toBe('5')
    expect(wrapper.get('.echart-card__unit').text()).toBe('次')
    expect(wrapper.find('[data-testid="echart-canvas"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="echart-empty"]').exists()).toBe(false)
  })

  it('注册按需模块并在容器上初始化 echarts', () => {
    mountCard()

    expect(coreMock.use).toHaveBeenCalledTimes(1)
    expect(coreMock.init).toHaveBeenCalledTimes(1)
    expect(coreMock.init.mock.calls[0][0]).toBeInstanceOf(HTMLElement)
  })

  it('首屏 option 是单条平滑折线，坐标轴取自 props', () => {
    mountCard()
    const option = lastOption()

    expect(option.series).toHaveLength(1)
    expect(option.series[0]).toMatchObject({ type: 'line', smooth: true, showSymbol: false, data: [2, 3] })
    expect(option.xAxis).toMatchObject({ type: 'category', data: ['09-25', '09-26'] })
    expect(option.yAxis).toMatchObject({ type: 'value', minInterval: 1 })
    expect(option.tooltip).toMatchObject({ trigger: 'axis' })
  })

  it('配色读取 design tokens 的 CSS 变量而不是硬编码色值', () => {
    vi.spyOn(window, 'getComputedStyle').mockReturnValue({
      getPropertyValue: (name: string) => TOKENS[name] ?? '',
    } as unknown as CSSStyleDeclaration)
    mountCard()
    const option = lastOption()

    expect(option.color).toEqual([TOKENS['--color-primary-500']])
    expect(option.xAxis.axisLine.lineStyle.color).toBe(TOKENS['--color-border-default'])
    expect(option.yAxis.axisLabel.color).toBe(TOKENS['--color-text-tertiary'])
  })

  it('令牌缺失时回落到 echarts 默认主题（不写死颜色）', () => {
    mountCard()
    expect(lastOption().color).toBeUndefined()
  })

  it('props 变化后重设 option', async () => {
    const wrapper = mountCard()
    await wrapper.setProps({ labels: ['09-26'], values: [7], total: 7 })

    expect(chart().setOption).toHaveBeenCalledTimes(2)
    expect(lastOption().series[0].data).toEqual([7])
  })

  it('窗口尺寸变化时调用 resize', async () => {
    mountCard()
    window.dispatchEvent(new Event('resize'))
    expect(chart().resize).toHaveBeenCalledTimes(1)
  })

  it('卸载时释放实例并摘掉 resize 监听', () => {
    const wrapper = mountCard()
    wrapper.unmount()

    const instance = chart()
    expect(instance.dispose).toHaveBeenCalledTimes(1)
    window.dispatchEvent(new Event('resize'))
    expect(instance.resize).not.toHaveBeenCalled()
  })

  it('没有日期标签时给出空数据提示', () => {
    const wrapper = mountCard({ labels: [], values: [], total: 0 })

    expect(wrapper.find('[data-testid="echart-empty"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="echart-canvas"]').attributes('aria-label')).toBe('运行次数趋势图')
  })
})

it('recolors the same chart and tooltip without changing data or adding listeners', async () => {
  const release = installTheme()
  const adds = vi.spyOn(window, 'addEventListener')
  const removes = vi.spyOn(window, 'removeEventListener')
  vi.spyOn(window, 'getComputedStyle').mockImplementation(() => ({
    getPropertyValue: (name: string) => document.documentElement.dataset.theme === 'dark'
      ? ({ '--color-primary-500': '#aaa3ff', '--color-bg-raised': '#253247', '--color-text-primary': '#f0f3f8', '--color-border-default': '#344155' }[name] ?? '')
      : ({ ...TOKENS, '--color-bg-raised': '#ffffff', '--color-text-primary': '#202939' }[name] ?? ''),
  }) as CSSStyleDeclaration)
  const wrapper = mountCard()
  const instance = chart()
  try {
    for (let n = 0; n < 5; n++) { useTheme().toggleTheme(); await wrapper.vm.$nextTick() }
    expect(coreMock.init).toHaveBeenCalledTimes(1)
    expect(instance.dispose).not.toHaveBeenCalled()
    expect(instance.setOption).toHaveBeenCalledTimes(6)
    expect(lastOption().color).toEqual(['#aaa3ff'])
    expect(lastOption().tooltip).toMatchObject({ backgroundColor: '#253247', borderColor: '#344155', textStyle: { color: '#f0f3f8' } })
    expect(lastOption().series[0].data).toEqual([2, 3])
    expect(lastOption().xAxis.data).toEqual(['09-25', '09-26'])
    expect(adds.mock.calls.filter(([type]) => type === 'resize')).toHaveLength(1)
    wrapper.unmount()
    expect(instance.dispose).toHaveBeenCalledTimes(1)
    expect(removes.mock.calls.filter(([type]) => type === 'resize')).toHaveLength(1)
  } finally { wrapper.unmount(); release() }
})
