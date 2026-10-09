// @vitest-environment happy-dom
// Legacy audit log drawer remains available from run history; task execution is covered in workflow-execute-v2.
import { describe, expect, it } from 'vitest'
import { defineComponent, h } from 'vue'
import { mount, type VueWrapper } from '@vue/test-utils'
import WorkflowTraceDrawer from '@/views/workflow/WorkflowTraceDrawer.vue'
import type { ExecutionLogView } from '@/api/workflow'
const LOGS: ExecutionLogView[] = [
  {
    node_name: 'step_b',
    node_type: 'llm',
    timestamp: '2025-01-01T00:00:10Z',
    input_data: { prompt: 'hello' },
    output_data: { text: 'world' },
    execution_time_ms: 320,
    error: null,
  },
  {
    node_name: 'step_a',
    node_type: 'http',
    timestamp: '2025-01-01T00:00:00Z',
    input_data: { url: 'https://api.example.com' },
    output_data: { status: 200 },
    execution_time_ms: 150,
    error: null,
  },
  {
    node_name: 'step_c',
    node_type: 'llm',
    timestamp: '2025-01-01T00:00:20Z',
    input_data: { prompt: 'summarize' },
    output_data: null,
    execution_time_ms: 50,
    error: 'LLM rate limit exceeded',
  },
]

const ElDrawerStub = defineComponent({
  name: 'ElDrawer',
  props: { modelValue: Boolean, title: String, size: String },
  emits: ['update:modelValue'],
  setup(props, { slots, emit }) {
    return () =>
      h('div', { class: 'el-drawer-stub', 'data-visible': String(props.modelValue) }, [
        h('div', { class: 'el-drawer__header' }, props.title ?? ''),
        h('div', { class: 'el-drawer__body' }, slots.default ? slots.default() : undefined),
        h('button', {
          class: 'el-drawer__close',
          onClick: () => emit('update:modelValue', false),
        }, 'Close'),
      ])
  },
})

const ElTagStub = defineComponent({
  name: 'ElTag',
  props: { type: String, size: String },
  setup(props, { slots }) {
    return () =>
      h('span', { class: 'el-tag-stub', 'data-type': props.type ?? '' }, slots.default ? slots.default() : undefined)
  },
})

const ElIconStub = defineComponent({
  name: 'ElIcon',
  setup(_, { slots }) {
    return () => h('i', { class: 'el-icon-stub' }, slots.default ? slots.default() : undefined)
  },
})

function mountDrawer(overrides?: Record<string, unknown>): VueWrapper {
  return mount(WorkflowTraceDrawer, {
    props: {
      modelValue: true,
      ...overrides,
    },
    global: {
      stubs: {
        ElDrawer: ElDrawerStub,
        ElTag: ElTagStub,
        ElIcon: ElIconStub,
      },
    },
  })
}

describe('WorkflowTraceDrawer（spec-07）', () => {
  it('传 logs → 按 timestamp 升序渲染 N 个节点条目', () => {
    const wrapper = mountDrawer({ logs: LOGS })

    const entries = wrapper.findAll('.trace-entry')
    expect(entries).toHaveLength(3)

    expect(entries[0].text()).toContain('step_a')
    expect(entries[1].text()).toContain('step_b')
    expect(entries[2].text()).toContain('step_c')
  })

  it('某节点 error 非空 → 该条标红/错误样式', () => {
    const wrapper = mountDrawer({ logs: LOGS })

    const entries = wrapper.findAll('.trace-entry')
    const errorEntry = entries.find((e) => e.text().includes('step_c'))
    expect(errorEntry).toBeDefined()
    expect(errorEntry!.classes()).toContain('trace-entry--error')
  })

  it('logs 缺失 → 降级提示文案，无异常', () => {
    const wrapper = mountDrawer({})
    expect(wrapper.text()).toMatch(/未包含|轨迹|执行轨迹/)
  })

  it('logs 为空数组 → 降级提示文案', () => {
    const wrapper = mountDrawer({ logs: [] })
    expect(wrapper.text()).toMatch(/未包含|轨迹|执行轨迹/)
  })
})
