// @vitest-environment happy-dom
import { advancedValue } from '../helpers/bindingEditor'
import { expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, ref } from 'vue'
import NodeConfigPanel from '@/views/workflow/panel/NodeConfigPanel.vue'
import { createBlankWorkflow, type NodeV2DTO } from '@/workflow/v2Model'
import { DEFAULT_CONFIGS } from '../fixtures/node-descriptors'
import LoopNodeForm from '@/views/workflow/panel/LoopNodeForm.vue'
it('loop edits explicit membership, typed driver, parallel limits and rejects nesting', async () => {
  const node: NodeV2DTO = { key: 'loop_a', type: 'loop', name: '', inputs: {}, config: { ...DEFAULT_CONFIGS.loop }, outputs: [], is_answer: false }
  const definition = { ...createBlankWorkflow('test', 'task'), nodes: [node, { ...node, key: 'nested' }, { ...node, key: 'body_a', type: 'python' }] }
  const wrapper = mount(defineComponent({ components: { NodeConfigPanel }, setup: () => ({ node: ref(node), definition }), template: '<NodeConfigPanel :node="node" :definition="definition" @update:node="node = {...node, ...$event}" />' }))
  await wrapper.get('[data-testid="loop-member-body_a"]').setValue(true)
  expect(wrapper.get('[data-testid="loop-member-nested"]').attributes('disabled')).toBeDefined()
  await advancedValue(wrapper, 'config-items', '{"ref":["input","items"]}')
  await wrapper.get('[data-testid="loop-parallel"]').setValue(true)
  await wrapper.get('[data-testid="config-max_concurrency"]').setValue('3')
  expect((wrapper.vm as unknown as { node: NodeV2DTO }).node.config).toMatchObject({ body: ['body_a'], items: { ref: ['input', 'items'] }, parallel: true, max_concurrency: 3 })
  expect(wrapper.text()).toContain('零轮')
})

it('shows conflicting parallel configuration without normalizing away the DSL', () => {
  const config = { ...DEFAULT_CONFIGS.loop, body: ['a'], parallel: true, while: { op: 'truthy', left: true, right: null } }
  const wrapper = mount(LoopNodeForm, { props: { config } })
  expect(wrapper.get('[data-testid="loop-config-issue"]').text()).toContain('LOOP_CONFIG_INVALID')
  expect(wrapper.emitted('update:config')).toBeUndefined()
})
it('edits while, exit_when, first check and limit policies and removes items for while mode', async () => {
  const config = ref<Record<string, unknown>>({ ...DEFAULT_CONFIGS.loop, body: ['a'], items: [1] })
  const wrapper = mount(defineComponent({ components: { LoopNodeForm }, setup: () => ({ config }), template: '<LoopNodeForm :config="config" @update:config="config = $event" />' }))
  await wrapper.findAll('button').find(b => b.attributes('data-testid') === 'clear-config-items')!.trigger('click')
  expect(config.value).not.toHaveProperty('items')
  const conditions = wrapper.findAllComponents({ name: 'ConditionTreeEditor' })
  await conditions[0].get('[data-testid="condition-op"]').setValue('gt')
  await advancedValue(conditions[0], 'condition-left', '{"ref":["input","count"]}')
  await advancedValue(conditions[0], 'condition-right', '0')
  await conditions[1].get('[data-testid="condition-op"]').setValue('truthy')
  await advancedValue(conditions[1], 'condition-left', 'false')
  await wrapper.get('[data-testid="loop-check_before_first"]').setValue(true)
  await wrapper.get('[data-testid="loop-raise_on_max"]').setValue(true)
  await wrapper.get('[data-testid="config-max_iterations"]').setValue('4')
  expect(config.value).toMatchObject({ while: { op: 'gt', left: { ref: ['input', 'count'] }, right: 0 }, exit_when: { op: 'truthy', left: false, right: null }, check_before_first: true, raise_on_max: true, max_iterations: 4 })
  expect(wrapper.find('[data-testid="loop-config-issue"]').exists()).toBe(false)
})
it('keeps invalid condition drafts invalid through changes to another condition', async () => {
  const wrapper = mount(LoopNodeForm, { props: { config: { ...DEFAULT_CONFIGS.loop, items: null, while: { op: 'truthy', left: true, right: null } } } })
  const editors = wrapper.findAllComponents({ name: 'ConditionTreeEditor' })
  await advancedValue(editors[0], 'condition-left', '{bad')
  await editors[1].get('[data-testid="condition-op"]').setValue('eq')
  expect(wrapper.emitted('draft-validity')?.at(-1)).toEqual([true])
})

it('正式output不能选进Loop body，已存在的非法成员仍可取消', async () => {
  const definition = createBlankWorkflow('task', 'task')
  definition.nodes = [{ key: 'out', type: 'output', name: '结果', config: {}, inputs: {}, outputs: [], is_answer: false }]
  const wrapper = mount(LoopNodeForm, { props: { definition, nodeKey: 'loop', config: { items: [], body: [] } } })
  expect(wrapper.get('[data-testid="loop-member-out"]').attributes('disabled')).toBeDefined()
  await wrapper.setProps({ config: { items: [], body: ['out'] } })
  expect(wrapper.get('[data-testid="loop-member-out"]').attributes('disabled')).toBeUndefined()
  await wrapper.get('[data-testid="loop-member-out"]').setValue(false)
  expect(wrapper.emitted('update:config')!.at(-1)![0]).toMatchObject({ body: [] })
})
it('switches driver only after explicit application, preserves policies and explains overwritten bindings', async () => {
  const config = ref<Record<string, unknown>>({ items: { ref: ['input', 'rows'] }, body: ['body'], parallel: true, max_iterations: 7, extra: { keep: true } })
  const wrapper = mount(defineComponent({ components: { LoopNodeForm }, setup: () => ({ config }), template: '<LoopNodeForm :config="config" @update:config="config = $event" />' }))
  await wrapper.get('[data-testid="loop-mode"]').setValue('while')
  expect(config.value.items).toEqual({ ref: ['input', 'rows'] })
  expect(wrapper.get('[data-testid="loop-mode-impact"]').text()).toContain('items')
  await wrapper.get('[data-testid="loop-mode-apply"]').trigger('click')
  expect(config.value).not.toHaveProperty('items')
  expect(config.value).toMatchObject({ while: { op: 'truthy', left: true, right: null }, parallel: true, max_iterations: 7, extra: { keep: true } })
  expect(wrapper.find('[data-testid="loop-config-issue"]').exists()).toBe(true)
  await wrapper.get('[data-testid="loop-parallel"]').setValue(false)
  expect(wrapper.find('[data-testid="loop-config-issue"]').exists()).toBe(false)
  await wrapper.get('[data-testid="loop-mode"]').setValue('foreach')
  await wrapper.get('[data-testid="loop-mode-apply"]').trigger('click')
  expect(config.value).toMatchObject({ items: [], max_iterations: 7, extra: { keep: true } })
  expect(config.value).not.toHaveProperty('while')
})
it('offers typed list and reference modes for items but never permits new parallel boundary conditions', async () => {
  const wrapper = mount(LoopNodeForm, { props: { config: { items: [], body: ['body'], parallel: true } } })
  const items = wrapper.findAllComponents({ name: 'BoundValueField' }).find(field => field.props('testId') === 'config-items')!
  expect(items.get('[data-testid="binding-mode"]').find('option[value="ref"]').exists()).toBe(true)
  expect(items.get('[data-testid="binding-mode"]').find('option[value="template"]').exists()).toBe(false)
  expect(wrapper.get('[data-testid="loop-check_before_first"]').attributes('disabled')).toBeDefined()
  expect(wrapper.findAllComponents({ name: 'ConditionTreeEditor' })[1].props('readonly')).toBe(true)
})
