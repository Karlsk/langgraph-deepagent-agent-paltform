// @vitest-environment happy-dom
import { expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ConditionEdgeDialog from '@/views/workflow/canvas/ConditionEdgeDialog.vue'
import type { EdgeV2DTO } from '@/workflow/v2Model'
const edge: EdgeV2DTO = { source: 'a', target: 'b', label: null, condition: { op: 'eq', left: 'x', right: true } }
const global = { stubs: { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } } }
it('preserves typed v2 data on open and unchanged confirm', async () => {
  const w = mount(ConditionEdgeDialog, { props: { modelValue: true, edge, nodeNames: [{ key: 'a', name: 'A 节点' }, { key: 'b', name: 'B 节点' }] }, global })
  await w.get('[data-testid="edge-confirm"]').trigger('click')
  expect(w.emitted('confirm')?.[0][0]).toEqual({ target: 'b', label: null, condition: edge.condition })
})
it('retains invalid JSON and disables confirm until corrected; unary drops right', async () => {
  const w = mount(ConditionEdgeDialog, { props: { modelValue: true, edge, nodeNames: [{ key: 'a', name: 'A 节点' }, { key: 'b', name: 'B 节点' }] }, global })
  await w.findAllComponents({ name: 'BoundValueField' }).find(field => field.props('testId') === 'condition-right')!.get('[data-testid="binding-mode"]').setValue('json')
  await w.get('[data-testid="condition-right"]').setValue('{bad')
  expect(w.get('[data-testid="edge-confirm"]').attributes('disabled')).toBeDefined()
  await w.get('[data-testid="condition-op"]').setValue('truthy')
  await w.get('[data-testid="edge-confirm"]').trigger('click')
  expect(w.emitted('confirm')?.[0][0]).toMatchObject({ condition: { op: 'truthy', left: 'x', right: null } })
})
it('read-only has no confirm and cannot change fields', () => {
  const w = mount(ConditionEdgeDialog, { props: { modelValue: true, edge, nodeNames: [{ key: 'a', name: 'A 节点' }, { key: 'b', name: 'B 节点' }], readonly: true }, global })
  expect(w.find('[data-testid="edge-confirm"]').exists()).toBe(false)
  expect(w.get('fieldset').attributes('disabled')).toBeDefined()
})
it('can remove a condition or clear label, change target and reopen fresh', async () => {
  const w = mount(ConditionEdgeDialog, { props: { modelValue: true, edge: { ...edge, label: 'route' }, nodeNames: [{ key: 'a', name: 'A 节点' }, { key: 'b', name: 'B 节点' }] }, global })
  await w.get('[data-testid="condition-op"]').setValue('')
  await w.get('[data-testid="edge-target"]').setValue('END')
  await w.findAll('button').find(b => b.text() === '清除 label')!.trigger('click')
  await w.get('[data-testid="edge-confirm"]').trigger('click')
  expect(w.emitted('confirm')?.[0][0]).toEqual({ target: 'END', label: null, condition: null })
  await w.setProps({ modelValue: false })
  await w.setProps({ modelValue: true })
  expect((w.get('[data-testid="edge-target"]').element as HTMLSelectElement).value).toBe('b')
})
it('cancel closes the dialog without committing draft edits', async () => {
  const w = mount(ConditionEdgeDialog, { props: { modelValue: true, edge, nodeNames: [{ key: 'a', name: 'A 节点' }, { key: 'b', name: 'B 节点' }] }, global })
  await w.get('[data-testid="edge-label"]').setValue('unsaved')
  await w.findAll('button').find(b => b.text() === '取消')!.trigger('click')
  expect(w.emitted('confirm')).toBeUndefined()
  expect(w.emitted('update:modelValue')?.at(-1)).toEqual([false])
})

it('edits typed condition operands with a checkbox and preserves string text without JSON quoting', async () => {
  const w = mount(ConditionEdgeDialog, { props: { modelValue: true, edge, nodeNames: [] }, global })
  expect((w.get('[data-testid="condition-left"]').element as HTMLTextAreaElement).value).toBe('x')
  expect(w.get('[data-testid="condition-right"]').attributes('type')).toBe('checkbox')
  await w.get('[data-testid="condition-right"]').setValue(false)
  await w.get('[data-testid="edge-confirm"]').trigger('click')
  expect(w.emitted('confirm')?.[0][0]).toMatchObject({ condition: { op: 'eq', left: 'x', right: false } })
})
