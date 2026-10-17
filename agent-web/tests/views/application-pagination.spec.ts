// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import AgentList from '@/views/agent/AgentList.vue'
import AgentAppCard from '@/views/agent/AgentAppCard.vue'
import type { AgentAppRow } from '@/api/agentapps'
import type { PageResult } from '@/types'
import { appRow } from '../fixtures/application-cards'
import { resourceCardStubs } from '../helpers/resourceCardStubs'

const http = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn(), put: vi.fn(), del: vi.fn() }))
vi.mock('@/utils/request', () => http)
const feedback = vi.hoisted(() => ({ confirm: vi.fn().mockResolvedValue(undefined), message: Object.assign(vi.fn(), { error: vi.fn(), success: vi.fn() }) }))
vi.mock('element-plus', () => ({ ElMessage: feedback.message, ElMessageBox: { confirm: feedback.confirm } }))
const Pager = defineComponent({ name: 'ElPagination', props: ['currentPage', 'pageSize', 'total'], emits: ['current-change', 'size-change'], setup: () => () => h('div') })
const Input = defineComponent({ props: ['modelValue', 'placeholder'], emits: ['update:modelValue'], setup(props, { emit }) { return () => h('input', { placeholder: props.placeholder, value: props.modelValue, onInput: (event: Event) => emit('update:modelValue', (event.target as HTMLInputElement).value) }) } })
const Button = defineComponent({ props: ['loading', 'disabled'], emits: ['click'], setup(props, { slots, emit }) { return () => h('button', { disabled: props.disabled, onClick: () => emit('click') }, slots.default?.()) } })
let data: AgentAppRow[]
beforeEach(() => {
  vi.clearAllMocks()
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  data = Array.from({ length: 21 }, (_, index) => appRow({ id: index + 1, name: `app-${index + 1}` }))
  http.get.mockImplementation(async (path: string, config?: { params: { page: number; pageSize: number; keyword?: string } }) => {
    if (path !== '/apps/page') return []
    const { page, pageSize } = config!.params
    return { items: data.slice((page - 1) * pageSize, page * pageSize), total: data.length, page, pageSize }
  })
  http.del.mockImplementation(async (path: string) => { data = data.filter(row => row.id !== Number(path.split('/').at(-1))); return null })
})
afterEach(() => { vi.useRealTimers() })
function page() {
  return mount(AgentList, { global: { stubs: { ...resourceCardStubs, ElTable: true, ElTableColumn: true, ElPagination: Pager, ElInput: Input, ElButton: Button, ElForm: true, ElFormItem: true, ElSelect: true, ElOption: true, ElOptionGroup: true, ElIcon: true }, directives: { loading: () => undefined } } })
}
function pageCalls() { return http.get.mock.calls.filter(([path]) => path === '/apps/page').map(([, config]) => config.params) }
it('uses shared normalization after deleting the only record on the last page', async () => {
  const wrapper = page()
  await flushPromises()
  wrapper.findComponent(Pager).vm.$emit('current-change', 3)
  await flushPromises()
  const card = wrapper.findComponent(AgentAppCard)
  expect(card.exists()).toBe(true)
  await card.findAll('button').find(button => button.text() === '删除')!.trigger('click')
  await flushPromises()
  expect(http.del).toHaveBeenCalledExactlyOnceWith('/apps/21')
  expect(pageCalls().map(query => query.page)).toEqual([1, 3, 3, 2])
  expect(wrapper.findComponent(Pager).props('currentPage')).toBe(2)
  expect(wrapper.findAllComponents(AgentAppCard)).toHaveLength(10)
  wrapper.unmount()
})
it('debounces keyword, resets to page1 and rejects the old result while preserving current loading', async () => {
  const wrapper = page()
  await flushPromises()
  wrapper.findComponent(Pager).vm.$emit('current-change', 2)
  await flushPromises()
  let resolveA!: (rows: PageResult<AgentAppRow>) => void
  let resolveB!: (rows: PageResult<AgentAppRow>) => void
  http.get.mockImplementation((path: string, config?: { params: { keyword?: string } }) => {
    if (path !== '/apps/page') return Promise.resolve([])
    return new Promise(resolve => { if (config?.params.keyword === 'a') resolveA = resolve; else resolveB = resolve })
  })
  const input = wrapper.get('input[placeholder="按名称 / 系统提示模糊搜索"]')
  await input.setValue('a')
  await vi.advanceTimersByTimeAsync(299)
  expect(pageCalls()).toHaveLength(2)
  await vi.advanceTimersByTimeAsync(1)
  await input.setValue('b')
  await vi.advanceTimersByTimeAsync(300)
  expect(pageCalls().slice(-2)).toEqual([{ page:1,pageSize:10,keyword:'a' },{ page:1,pageSize:10,keyword:'b' }])
  resolveA({ items:[appRow({name:'old-a'})],total:1,page:1,pageSize:10 })
  await flushPromises()
  expect(wrapper.get('[aria-label="资源列表"]').attributes('aria-busy')).toBe('true')
  resolveB({ items:[appRow({name:'new-b'})],total:1,page:1,pageSize:10 })
  await flushPromises()
  expect(wrapper.text()).toContain('new-b')
  expect(wrapper.text()).not.toContain('old-a')
  expect(wrapper.get('[aria-label="资源列表"]').attributes('aria-busy')).toBe('false')
  wrapper.unmount()
})
it('keeps the filter and pageSize through explicit refresh without unsupported wire filters', async () => {
  const wrapper = page()
  await flushPromises()
  await wrapper.get('input[placeholder="按名称 / 系统提示模糊搜索"]').setValue('saved')
  await vi.advanceTimersByTimeAsync(300)
  wrapper.findComponent(Pager).vm.$emit('size-change', 20)
  await flushPromises()
  await wrapper.findAll('button').find(button => button.text() === '刷新')!.trigger('click')
  await flushPromises()
  expect(pageCalls().at(-1)).toEqual({ page:1,pageSize:20,keyword:'saved' })
  wrapper.unmount()
})
it('cancels a pending search debounce when the page unmounts', async () => {
  const wrapper = page()
  await flushPromises()
  await wrapper.get('input[placeholder="按名称 / 系统提示模糊搜索"]').setValue('not-sent')
  wrapper.unmount()
  await vi.advanceTimersByTimeAsync(300)
  expect(pageCalls()).toHaveLength(1)
})
