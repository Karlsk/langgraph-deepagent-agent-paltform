// @vitest-environment happy-dom
/**
 * WorkflowCreateDialog：类型卡选、名称→ID 自动 slug、ID 存在性预检与 created 事件。
 *
 * 真实挂载 WebAgentFormDialog（open/getForm/setSubmitting 流程），只 stub Element Plus 原语；
 * ElForm stub 复刻必填与 ID 正则校验，以便覆盖「校验不过不提交」路径。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'

import WorkflowCreateDialog from '@/views/workflow/WorkflowCreateDialog.vue'

const { elMessageMock } = vi.hoisted(() => {
  const fn = vi.fn()
  return { elMessageMock: Object.assign(fn, { error: vi.fn(), success: vi.fn(), warning: vi.fn() }) }
})
vi.mock('element-plus', () => ({ ElMessage: elMessageMock, ElMessageBox: { confirm: vi.fn() } }))

const listWorkflowsMock = vi.fn()
vi.mock('@/api/workflow', () => ({ listWorkflows: () => listWorkflowsMock() }))

const ID_RE = /^[A-Za-z0-9_-]{1,64}$/

const ElDialogStub = defineComponent({
  name: 'ElDialog',
  props: { modelValue: Boolean, title: String, width: String },
  emits: ['update:modelValue', 'close'],
  setup(props, { slots }) {
    return () =>
      props.modelValue
        ? h('div', { class: 'el-dialog-stub', 'data-title': props.title }, [slots.default?.(), slots.footer?.()])
        : null
  },
})

const ElFormStub = defineComponent({
  name: 'ElForm',
  props: { model: Object, rules: Object, labelWidth: String },
  setup(_props, { slots }) {
    return () => h('form', { class: 'el-form-stub' }, slots.default?.())
  },
  methods: {
    async validate(this: { model?: Record<string, unknown> }): Promise<void> {
      const model = this.model ?? {}
      if (!String(model.name ?? '').trim()) throw new Error('name_required')
      if (!ID_RE.test(String(model.workflow_id ?? ''))) throw new Error('workflow_id_invalid')
    },
    clearValidate(): void {},
  },
})

const ElFormItemStub = defineComponent({
  name: 'ElFormItem',
  props: { label: String, prop: String },
  setup(props, { slots }) {
    return () => h('div', { class: 'el-form-item-stub', 'data-prop': props.prop ?? '' }, slots.default?.())
  },
})

const ElInputStub = defineComponent({
  name: 'ElInput',
  props: { modelValue: String, type: String, rows: Number, maxlength: [String, Number], placeholder: String },
  emits: ['update:modelValue', 'input'],
  setup(props, { emit }) {
    return () =>
      h(props.type === 'textarea' ? 'textarea' : 'input', {
        class: 'el-input-stub',
        'data-type': props.type ?? 'text',
        value: props.modelValue ?? '',
        onInput: (event: Event) => {
          const value = (event.target as HTMLInputElement).value
          emit('update:modelValue', value)
          emit('input', value)
        },
      })
  },
})

const ElButtonStub = defineComponent({
  name: 'ElButton',
  props: { loading: Boolean, disabled: Boolean },
  emits: ['click'],
  setup(props, { emit, slots, attrs }) {
    return () =>
      h(
        'button',
        { class: attrs.class, 'data-loading': String(!!props.loading), onClick: () => emit('click') },
        slots.default?.(),
      )
  },
})

const STUBS = {
  ElDialog: ElDialogStub,
  ElForm: ElFormStub,
  ElFormItem: ElFormItemStub,
  ElInput: ElInputStub,
  ElButton: ElButtonStub,
}

function mountDialog(): VueWrapper {
  return mount(WorkflowCreateDialog, { global: { stubs: STUBS } })
}

async function open(wrapper: VueWrapper): Promise<void> {
  ;(wrapper.vm as unknown as { open: () => void }).open()
  await flushPromises()
}

function confirmButton(wrapper: VueWrapper) {
  const buttons = wrapper.findAllComponents(ElButtonStub)
  const target = buttons.find((button) => button.text() === '确定')
  if (!target) throw new Error('确定 button not found')
  return target
}

function field(wrapper: VueWrapper, testId: string) {
  return wrapper.get(`[data-testid="${testId}"]`)
}

beforeEach(() => {
  vi.clearAllMocks()
  elMessageMock.mockReset()
  listWorkflowsMock.mockResolvedValue([{ workflow_id: 'wf-existing', node_count: 1, entry_point: 'start' }])
})

describe('WorkflowCreateDialog 表单初值与类型卡', () => {
  it('open() 后弹窗可见，默认 task、字段为空', async () => {
    const wrapper = mountDialog()
    expect(wrapper.find('.el-dialog-stub').exists()).toBe(false)

    await open(wrapper)
    expect(wrapper.get('.el-dialog-stub').attributes('data-title')).toBe('新建工作流')
    expect(wrapper.get('[data-testid="create-kind-task"]').attributes('aria-pressed')).toBe('true')
    expect(wrapper.get('[data-testid="create-kind-chat"]').attributes('aria-pressed')).toBe('false')
    expect((field(wrapper, 'create-name').element as HTMLInputElement).value).toBe('')
    expect((field(wrapper, 'create-workflow-id').element as HTMLInputElement).value).toBe('')
  })

  it('点类型卡切换 kind', async () => {
    const wrapper = mountDialog()
    await open(wrapper)

    await wrapper.get('[data-testid="create-kind-chat"]').trigger('click')
    expect(wrapper.get('[data-testid="create-kind-chat"]').attributes('aria-pressed')).toBe('true')
    expect(wrapper.get('[data-testid="create-kind-task"]').attributes('aria-pressed')).toBe('false')
  })
})

describe('WorkflowCreateDialog ID 自动生成', () => {
  it('英文名 → slug + 随机后缀；中文名 → workflow 前缀', async () => {
    const wrapper = mountDialog()
    await open(wrapper)

    await field(wrapper, 'create-name').setValue('Alpha Flow')
    expect((field(wrapper, 'create-workflow-id').element as HTMLInputElement).value).toMatch(/^alpha_flow_[a-z0-9]{4}$/)

    await field(wrapper, 'create-name').setValue('巡检流程')
    expect((field(wrapper, 'create-workflow-id').element as HTMLInputElement).value).toMatch(/^workflow_[a-z0-9]{4}$/)

    await field(wrapper, 'create-name').setValue('SDN 巡检流')
    expect((field(wrapper, 'create-workflow-id').element as HTMLInputElement).value).toMatch(/^sdn_[a-z0-9]{4}$/)
  })

  it('手改过 ID 后不再被名称覆盖', async () => {
    const wrapper = mountDialog()
    await open(wrapper)

    await field(wrapper, 'create-name').setValue('Alpha')
    await field(wrapper, 'create-workflow-id').setValue('my_fixed_id')
    await field(wrapper, 'create-name').setValue('Beta')

    expect((field(wrapper, 'create-workflow-id').element as HTMLInputElement).value).toBe('my_fixed_id')
  })
})

describe('WorkflowCreateDialog 提交', () => {
  it('无冲突 → emit created 并关闭弹窗', async () => {
    const wrapper = mountDialog()
    await open(wrapper)
    await field(wrapper, 'create-name').setValue('Alpha Flow')
    await field(wrapper, 'create-description').setValue('每日巡检')
    await wrapper.get('[data-testid="create-kind-chat"]').trigger('click')

    await confirmButton(wrapper).trigger('click')
    await flushPromises()

    expect(listWorkflowsMock).toHaveBeenCalledTimes(1)
    const created = wrapper.emitted('created')
    expect(created).toHaveLength(1)
    const init = created![0]![0] as Record<string, string>
    expect(init.kind).toBe('chat')
    expect(init.name).toBe('Alpha Flow')
    expect(init.description).toBe('每日巡检')
    expect(init.workflowId).toMatch(/^alpha_flow_[a-z0-9]{4}$/)
    expect(wrapper.find('.el-dialog-stub').exists()).toBe(false)
  })

  it('ID 已存在 → 提示冲突、不 emit、弹窗保持打开（PUT 是整体覆盖语义）', async () => {
    const wrapper = mountDialog()
    await open(wrapper)
    await field(wrapper, 'create-name').setValue('Existing')
    await field(wrapper, 'create-workflow-id').setValue('wf-existing')

    await confirmButton(wrapper).trigger('click')
    await flushPromises()

    expect(elMessageMock).toHaveBeenCalledWith(
      expect.objectContaining({ type: 'error', message: expect.stringContaining('wf-existing') }),
    )
    expect(wrapper.emitted('created')).toBeUndefined()
    expect(wrapper.find('.el-dialog-stub').exists()).toBe(true)
    expect(confirmButton(wrapper).attributes('data-loading')).toBe('false')
  })

  it('预检接口失败 → 不阻断创建（保存时后端仍会拒绝冲突）', async () => {
    listWorkflowsMock.mockRejectedValue(new Error('offline'))
    const wrapper = mountDialog()
    await open(wrapper)
    await field(wrapper, 'create-name').setValue('Alpha')

    await confirmButton(wrapper).trigger('click')
    await flushPromises()

    expect(wrapper.emitted('created')).toHaveLength(1)
    expect(wrapper.find('.el-dialog-stub').exists()).toBe(false)
  })

  it('校验不过（名称为空）→ 不查询列表、不 emit', async () => {
    const wrapper = mountDialog()
    await open(wrapper)

    await confirmButton(wrapper).trigger('click')
    await flushPromises()

    expect(listWorkflowsMock).not.toHaveBeenCalled()
    expect(wrapper.emitted('created')).toBeUndefined()
    expect(wrapper.find('.el-dialog-stub').exists()).toBe(true)
  })
})

it('ignores an old preflight completion while a new create dialog is submitting', async () => {
  let resolveA!: (rows: unknown[]) => void
  let resolveB!: (rows: unknown[]) => void
  listWorkflowsMock.mockImplementationOnce(() => new Promise(done => { resolveA = done }))
  listWorkflowsMock.mockImplementationOnce(() => new Promise(done => { resolveB = done }))
  const wrapper = mountDialog()
  try {
    await open(wrapper)
    await field(wrapper, 'create-name').setValue('A')
    await field(wrapper, 'create-workflow-id').setValue('workflow-a')
    await confirmButton(wrapper).trigger('click')
    await flushPromises()
    const dialog = wrapper.findComponent({ name: 'WebAgentFormDialog' })
    dialog.vm.close()
    await flushPromises()
    await open(wrapper)
    await field(wrapper, 'create-name').setValue('B')
    await field(wrapper, 'create-workflow-id').setValue('workflow-b')
    await confirmButton(wrapper).trigger('click')
    await flushPromises()
    resolveA([])
    await flushPromises()
    expect(wrapper.emitted('created')).toBeUndefined()
    expect(dialog.props('modelValue')).toBe(true)
    expect(confirmButton(wrapper).attributes('data-loading')).toBe('true')
    resolveB([])
    await flushPromises()
    expect(wrapper.emitted('created')).toEqual([[{ workflowId: 'workflow-b', kind: 'task', name: 'B', description: '' }]])
  } finally {
    resolveA?.([])
    resolveB?.([])
    await flushPromises()
    wrapper.unmount()
  }
})
