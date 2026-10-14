// @vitest-environment happy-dom
/**
 * IoSchemaDialog 组件测试：input 分支标题与 chat 锁定、task 输出分支
 * （节点切换 / 并集重算 / 派生节点物化回声 / 未归属字段分配与删除）、
 * chat 输出分支只读固定出口，且不再提供 io-add-answer。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import type { Component } from 'vue'

const elementPlus = vi.hoisted(() => ({ message: vi.fn(), confirm: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: elementPlus.message, ElMessageBox: { confirm: elementPlus.confirm } }))

import IoSchemaDialog from '@/views/workflow/IoSchemaDialog.vue'
import FieldDefEditor from '@/views/workflow/panel/FieldDefEditor.vue'
import ChatAnswerOutlet from '@/views/workflow/panel/ChatAnswerOutlet.vue'
import {
  createBlankWorkflow, type EdgeV2DTO, type FieldDefDTO, type NodeV2DTO,
  type WorkflowDefinitionV2DTO,
} from '@/workflow/v2Model'

const stubs = { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } }

function node(key: string, type = 'llm', isAnswer = false): NodeV2DTO {
  return { key, type, name: key, inputs: {}, config: {}, outputs: [], is_answer: isAnswer }
}
function edge(source: string, target: string): EdgeV2DTO {
  return { source, target, condition: null, label: null }
}
function field(key: string, type: FieldDefDTO['type'] = 'str', overrides: Partial<FieldDefDTO> = {}): FieldDefDTO {
  return { key, type, required: true, default: null, description: '', ...overrides }
}
function definition(overrides: Partial<WorkflowDefinitionV2DTO> = {}): WorkflowDefinitionV2DTO {
  return {
    ...createBlankWorkflow('flow', 'task'),
    nodes: [node('llm_1')], edges: [edge('llm_1', 'END')],
    outputs: [field('response', 'str', { description: '答复' })],
    ui_layout: {},
    ...overrides,
  }
}
function mountDialog(overrides: Partial<WorkflowDefinitionV2DTO> = {}, readonly = false) {
  return mount(IoSchemaDialog as Component, {
    props: { definition: definition(overrides), catalog: null, readonly }, global: { stubs },
  })
}
async function openAs(wrapper: ReturnType<typeof mountDialog>, slot: 'input' | 'output', canvasId: string | null = null) {
  ;(wrapper.vm as unknown as { open: (slot: 'input' | 'output', canvasId?: string | null) => void }).open(slot, canvasId)
  await wrapper.vm.$nextTick()
}
function lastPatch(wrapper: ReturnType<typeof mountDialog>) {
  return wrapper.emitted('patch')!.at(-1)![0] as Partial<WorkflowDefinitionV2DTO>
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('IoSchemaDialog 输入分支', () => {
  it('标题为「输入 Schema（input_schema）」，字段编辑 patch inputs', async () => {
    const wrapper = mountDialog({ inputs: [field('q')] })
    await openAs(wrapper, 'input')
    expect(wrapper.get('[data-testid="io-schema-title"]').text()).toBe('输入 Schema（input_schema）')
    expect(wrapper.getComponent(FieldDefEditor).props('modelValue')).toEqual([field('q')])
    wrapper.getComponent(FieldDefEditor).vm.$emit('update:modelValue', [{ ...field('q'), key: 'renamed' }])
    expect(lastPatch(wrapper)).toEqual({ inputs: [{ ...field('q'), key: 'renamed' }] })
    wrapper.getComponent(FieldDefEditor).vm.$emit('draft-validity', true)
    expect(wrapper.emitted('draft-validity')!.at(-1)![0]).toBe(true)
  })

  it('chat 下输入编辑器只读并提示 KIND_INPUTS_FORBIDDEN', async () => {
    const wrapper = mountDialog({ kind: 'chat', inputs: [field('q')], nodes: [node('llm_1', 'llm', true)] })
    await openAs(wrapper, 'input')
    expect(wrapper.get('[role="alert"]').text()).toContain('KIND_INPUTS_FORBIDDEN')
    expect(wrapper.getComponent(FieldDefEditor).props('readonly')).toBe(true)
  })
})

describe('IoSchemaDialog chat 输出分支', () => {
  it('渲染只读固定出口，转发 patch，且没有 io-add-answer', async () => {
    const wrapper = mountDialog({ kind: 'chat', nodes: [node('llm_1', 'llm', true)], outputs: [] })
    await openAs(wrapper, 'output')
    expect(wrapper.get('[data-testid="io-schema-title"]').text()).toBe('输出（chat 固定流式出口）')
    expect(wrapper.findComponent(ChatAnswerOutlet).exists()).toBe(true)
    expect(wrapper.findComponent(FieldDefEditor).exists()).toBe(false)
    expect(wrapper.find('[data-testid="io-add-answer"]').exists()).toBe(false)

    wrapper.getComponent(ChatAnswerOutlet).vm.$emit('patch', { outputs: [] })
    expect(lastPatch(wrapper)).toEqual({ outputs: [] })
  })

  it('chat 自己不写 definition.outputs：打开与来回切换都不产生 patch', async () => {
    const wrapper = mountDialog({ kind: 'chat', nodes: [node('llm_1', 'llm', true)], outputs: [] })
    await openAs(wrapper, 'output')
    await openAs(wrapper, 'input')
    await openAs(wrapper, 'output')
    await wrapper.get('[data-testid="io-schema-close"]').trigger('click')
    expect(wrapper.emitted('patch')).toBeUndefined()
  })
})

it('does not silently clear an input JSON draft on close or reopen', async () => {
  const wrapper = mountDialog({ inputs: [field('query', 'object', { default: {} })] })
  await openAs(wrapper, 'input')
  wrapper.getComponent(FieldDefEditor).vm.$emit('draft-validity', true)
  await wrapper.vm.$nextTick()
  await wrapper.get('[data-testid="io-schema-close"]').trigger('click')
  await openAs(wrapper, 'output')
  expect(wrapper.emitted('draft-validity')?.at(-1)?.[0]).toBe(true)
  expect(wrapper.findComponent(FieldDefEditor).exists()).toBe(true)
  expect(wrapper.get('[data-testid="io-schema-close"]').attributes('disabled')).toBeDefined()
})
