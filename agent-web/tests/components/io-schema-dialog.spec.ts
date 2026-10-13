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
import OutputFieldsEditor from '@/views/workflow/panel/OutputFieldsEditor.vue'
import ChatAnswerOutlet from '@/views/workflow/panel/ChatAnswerOutlet.vue'
import { outputNodeId } from '@/workflow/v2IoNodes'
import {
  createBlankWorkflow, type EdgeV2DTO, type FieldDefDTO, type NodeV2DTO, type OutputFieldDraftDTO,
  type WorkflowDefinitionV2DTO,
} from '@/workflow/v2Model'

const stubs = { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } }
const REF = ['nodes', 'llm_1', 'outputs', 'response']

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
    ui_layout: { outputs: [{ id: 'out-1', source: 'llm_1', x: 100, y: 0, fields: [{ key: 'response', ref: REF, description: '答复' }] }] },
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

describe('IoSchemaDialog task 输出分支', () => {
  it('渲染输出字段编辑器而不是 FieldDefEditor，空 outputs 报 KIND_OUTPUTS_REQUIRED', async () => {
    const wrapper = mountDialog()
    await openAs(wrapper, 'output')
    expect(wrapper.get('[data-testid="io-schema-title"]').text()).toBe('输出 Schema（outputs）')
    expect(wrapper.findComponent(FieldDefEditor).exists()).toBe(false)
    expect(wrapper.getComponent(OutputFieldsEditor).props('fields')).toEqual([{ key: 'response', ref: REF, description: '答复' }])
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)

    const empty = mountDialog({ outputs: [], ui_layout: {} })
    await openAs(empty, 'output')
    expect(empty.get('[role="alert"]').text()).toContain('KIND_OUTPUTS_REQUIRED')
  })

  it('字段编辑并集重算：required/default 从旧条目保留，说明取草稿', async () => {
    const wrapper = mountDialog()
    await openAs(wrapper, 'output')
    wrapper.getComponent(OutputFieldsEditor).vm.$emit('update:fields', [{ key: 'response', ref: REF, description: '新说明' }] as OutputFieldDraftDTO[])
    expect(lastPatch(wrapper)).toEqual({
      ui_layout: { outputs: [{ id: 'out-1', source: 'llm_1', x: 100, y: 0, fields: [{ key: 'response', ref: REF, description: '新说明' }] }] },
      outputs: [{ key: 'response', type: 'str', required: true, default: null, description: '新说明' }],
    })
  })

  it('END 边投影节点 fields 恒空、已声明键落未归属区；一经编辑即物化，弹窗靠本地回声保持不闪断', async () => {
    const wrapper = mountDialog({ ui_layout: {} })
    await openAs(wrapper, 'output')
    expect(wrapper.getComponent(OutputFieldsEditor).props('fields')).toEqual([])
    expect(wrapper.find('[data-testid="unclaimed-response"]').exists()).toBe(true)
    wrapper.getComponent(OutputFieldsEditor).vm.$emit('update:fields', [{ key: 'response', ref: REF, description: '改' }] as OutputFieldDraftDTO[])
    await wrapper.vm.$nextTick()

    const patch = lastPatch(wrapper)
    const stored = (patch.ui_layout as { outputs: Array<{ id: string; source: string | null; x: number; y: number }> }).outputs
    expect(stored).toHaveLength(1)
    expect(stored[0]).toMatchObject({ source: 'llm_1', x: 720, y: 0 })
    expect(stored[0].id).toBeTruthy()
    expect(patch.outputs).toEqual([{ key: 'response', type: 'str', required: true, default: null, description: '改' }])
    // props 还没回流，编辑器必须仍然挂在新的 canvasId 上。
    expect(wrapper.find('[data-testid="output-fields-editor"]').exists()).toBe(true)
    expect((wrapper.get('[data-testid="output-node-select"]').element as HTMLSelectElement).value).toBe(outputNodeId(stored[0].id))
  })

  it('输出节点切换器编辑各自字段', async () => {
    const wrapper = mountDialog({
      nodes: [node('llm_1'), node('http_1', 'http')],
      edges: [edge('llm_1', 'END'), edge('http_1', 'END')],
      outputs: [field('response'), field('status_code', 'int')],
      ui_layout: { outputs: [
        { id: 'out-1', source: 'llm_1', x: 100, y: 0, fields: [{ key: 'response', ref: REF, description: '' }] },
        { id: 'out-2', source: 'http_1', x: 400, y: 0, fields: [{ key: 'status_code', ref: ['nodes', 'http_1', 'outputs', 'status_code'], description: '' }] },
      ] },
    })
    await openAs(wrapper, 'output', outputNodeId('out-2'))
    expect(wrapper.getComponent(OutputFieldsEditor).props('fields')).toEqual([
      { key: 'status_code', ref: ['nodes', 'http_1', 'outputs', 'status_code'], description: '' },
    ])
    await wrapper.get('[data-testid="output-node-select"]').setValue(outputNodeId('out-1'))
    expect(wrapper.getComponent(OutputFieldsEditor).props('fields')).toEqual([{ key: 'response', ref: REF, description: '' }])
  })

  it('未归属字段只读列出并给 V-23 判定，可分配到当前输出节点', async () => {
    const wrapper = mountDialog({ outputs: [field('response', 'str', { description: '答复' }), field('ghost', 'json')] })
    await openAs(wrapper, 'output')
    expect(wrapper.get('[data-testid="unclaimed-ghost"]').text()).toBe('ghost')
    expect(wrapper.get('[data-testid="unclaimed-ghost-verdict"]').text()).toContain('OUTPUT_KEY_UNPROJECTED')

    await wrapper.get('[data-testid="unclaimed-ghost-assign"]').trigger('click')
    const patch = lastPatch(wrapper)
    expect((patch.ui_layout as { outputs: Array<{ fields: OutputFieldDraftDTO[] }> }).outputs[0].fields).toEqual([
      { key: 'response', ref: REF, description: '答复' },
      { key: 'ghost', ref: null, description: '' },
    ])
    expect(patch.outputs).toEqual([
      { key: 'response', type: 'str', required: true, default: null, description: '答复' },
      { key: 'ghost', type: 'json', required: true, default: null, description: '' },
    ])
  })

  it('未归属字段可显式删除', async () => {
    const wrapper = mountDialog({ outputs: [field('response', 'str', { description: '答复' }), field('ghost', 'json')] })
    await openAs(wrapper, 'output')
    await wrapper.get('[data-testid="unclaimed-ghost-remove"]').trigger('click')
    expect(lastPatch(wrapper)).toEqual({ outputs: [field('response', 'str', { description: '答复' })] })
  })

  it('readonly 下不写回', async () => {
    const wrapper = mountDialog({}, true)
    await openAs(wrapper, 'output')
    wrapper.getComponent(OutputFieldsEditor).vm.$emit('update:fields', [] as OutputFieldDraftDTO[])
    expect(wrapper.emitted('patch')).toBeUndefined()
  })

  it('「删除输出节点」按钮：emit remove，选中切到剩余第一个，readonly 禁用', async () => {
    const wrapper = mountDialog()
    await openAs(wrapper, 'output', outputNodeId('out-1'))
    await wrapper.get('[data-testid="io-remove-output"]').trigger('click')
    expect(wrapper.emitted('remove')).toEqual([[outputNodeId('out-1')]])
    expect((wrapper.get('[data-testid="output-node-select"]').element as HTMLSelectElement).value).toBe('')

    const multi = mountDialog({
      nodes: [node('llm_1'), node('http_1', 'http')],
      edges: [edge('llm_1', 'END'), edge('http_1', 'END')],
      outputs: [field('response'), field('status_code', 'int')],
      ui_layout: { outputs: [
        { id: 'out-1', source: 'llm_1', x: 100, y: 0, fields: [{ key: 'response', ref: REF, description: '' }] },
        { id: 'out-2', source: 'http_1', x: 400, y: 0, fields: [{ key: 'status_code', ref: ['nodes', 'http_1', 'outputs', 'status_code'], description: '' }] },
      ] },
    })
    await openAs(multi, 'output', outputNodeId('out-1'))
    await multi.get('[data-testid="io-remove-output"]').trigger('click')
    expect(multi.emitted('remove')).toEqual([[outputNodeId('out-1')]])
    expect((multi.get('[data-testid="output-node-select"]').element as HTMLSelectElement).value).toBe(outputNodeId('out-2'))

    const ro = mountDialog({}, true)
    await openAs(ro, 'output', outputNodeId('out-1'))
    expect((ro.get('[data-testid="io-remove-output"]').element as HTMLButtonElement).disabled).toBe(true)
  })
})

describe('IoSchemaDialog chat 输出分支', () => {
  it('渲染只读固定出口，转发 patch，且没有 io-add-answer', async () => {
    const wrapper = mountDialog({ kind: 'chat', nodes: [node('llm_1', 'llm', true)], outputs: [] })
    await openAs(wrapper, 'output')
    expect(wrapper.get('[data-testid="io-schema-title"]').text()).toBe('输出（chat 固定流式出口）')
    expect(wrapper.findComponent(ChatAnswerOutlet).exists()).toBe(true)
    expect(wrapper.findComponent(OutputFieldsEditor).exists()).toBe(false)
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
