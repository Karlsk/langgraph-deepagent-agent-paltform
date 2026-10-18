// @vitest-environment happy-dom
import { expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import WorkflowIoPanel from '@/views/workflow/panel/WorkflowIoPanel.vue'
import FieldDefEditor from '@/views/workflow/panel/FieldDefEditor.vue'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
it('retains input raw text across output display and discards only the active slot', async () => {
 const w = mount(WorkflowIoPanel, { props: { definition: cloneWorkflow(richWorkflow), slot: 'input' } })
 const input = w.findAllComponents(FieldDefEditor)[0]
 const field = input.findAll('textarea')[0]; await field.setValue('{bad')
 await w.setProps({ slot: 'output' }); w.vm.discardDraft(); await w.vm.$nextTick()
 await w.setProps({ slot: 'input' }); expect((w.findAllComponents(FieldDefEditor)[0].findAll('textarea')[0].element as HTMLTextAreaElement).value).toBe('{bad')
 expect(w.emitted('draft-validity')?.at(-1)).toEqual([true])
 w.vm.discardDraft(); await w.vm.$nextTick(); expect(w.emitted('draft-validity')?.at(-1)).toEqual([false])
})
it('keeps chat input readonly and exposes the existing Answer outlet', async () => {
 const w = mount(WorkflowIoPanel, { props: { definition: { ...cloneWorkflow(richWorkflow), kind: 'chat', inputs: [], outputs: [] }, slot: 'input' } })
 expect(w.text()).toContain('KIND_INPUTS_FORBIDDEN'); expect(w.getComponent(FieldDefEditor).props('readonly')).toBe(true)
 await w.setProps({ slot: 'output' }); expect(w.text()).toContain('chat 固定流式出口')
 expect(w.emitted('patch')).toBeUndefined()
})
it('forwards input field changes and preserves output locked types', async () => {
 const w = mount(WorkflowIoPanel, { props: { definition: cloneWorkflow(richWorkflow), slot: 'input' } })
 w.findAllComponents(FieldDefEditor)[0].vm.$emit('update:modelValue', [])
 expect(w.emitted('patch')?.at(-1)).toEqual([{ inputs: [] }])
 await w.setProps({ slot: 'output' }); expect(w.findAllComponents(FieldDefEditor).find(field => field.props('lockTypes'))).toBeDefined()
})
