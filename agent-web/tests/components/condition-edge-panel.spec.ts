// @vitest-environment happy-dom
import { expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ConditionEdgePanel from '@/views/workflow/canvas/ConditionEdgePanel.vue'
import type { EdgeV2DTO } from '@/workflow/v2Model'
const edge: EdgeV2DTO = { source: 'a', target: 'b', label: null, condition: { op: 'eq', left: 'x', right: true } }
function panel(readonly = false) { return mount(ConditionEdgePanel, { props: { edge, revision: 7, nodeNames: [{ key: 'b', name: 'B' }], readonly } }) }
it('refreshes an idle edge snapshot and revision before the next edit', async () => {
 const w = panel(); const current = { ...edge, label: 'external label', target: 'END' }
 await w.setProps({ revision: 8, edge: current })
 expect(w.vm.pending).toBe(false)
 expect(w.vm.captureDraft()).toEqual({ revision: 8, patch: { target: 'END', condition: edge.condition, label: 'external label' } })
 await w.get('[data-testid="edge-label"]').setValue('new edit')
 expect(w.vm.captureDraft()?.revision).toBe(8)
})
it('stages a typed patch without committing and keeps its opening revision after external changes', async () => {
 const w = panel(); await w.get('[data-testid="edge-label"]').setValue('pending')
 expect(w.vm.pending).toBe(true); expect(w.emitted('apply')).toBeUndefined()
 await w.setProps({ revision: 8, edge: { ...edge, target: 'c' } })
 expect(w.vm.captureDraft()).toEqual({ revision: 7, patch: { target: 'b', condition: edge.condition, label: 'pending' } })
 await w.get('[data-testid="edge-confirm"]').trigger('click'); expect(w.emitted('apply')).toHaveLength(1)
 w.vm.discardDraft(); await w.vm.$nextTick()
 expect(w.vm.pending).toBe(false); expect(w.vm.captureDraft()?.revision).toBe(8)
})
it('retains invalid condition input until explicit discard and supports unary operators', async () => {
 const w = panel(); const right = w.findAllComponents({ name: 'BoundValueField' }).find(field => field.props('testId') === 'condition-right')!
 await right.get('[data-testid="binding-mode"]').setValue('json'); await w.get('[data-testid="condition-right"]').setValue('{bad')
 expect(w.vm.invalid).toBe(true); expect(w.vm.captureDraft()).toBeNull()
 await w.get('[data-testid="condition-op"]').setValue('truthy')
 expect(w.vm.captureDraft()?.patch.condition).toEqual({ op: 'truthy', left: 'x', right: null })
 w.vm.discardDraft(); await w.vm.$nextTick(); expect(w.vm.invalid).toBe(false)
})
it('does not expose apply or return a writable patch when readonly', () => {
 const w = panel(true); expect(w.find('[data-testid="edge-confirm"]').exists()).toBe(false)
 expect(w.vm.captureDraft()).toBeNull(); expect(w.get('fieldset').attributes('disabled')).toBeDefined()
})
it('can clear label and condition, change target, then discard without changing the source edge', async () => {
 const w = panel(); await w.get('[data-testid="condition-op"]').setValue(''); await w.get('[data-testid="edge-target"]').setValue('END')
 await w.findAll('button').find(button => button.text() === '清除 label')!.trigger('click')
 expect(w.vm.captureDraft()?.patch).toEqual({ target: 'END', condition: null, label: null })
 w.vm.discardDraft(); await w.vm.$nextTick(); expect(w.vm.captureDraft()?.patch).toEqual({ target: 'b', condition: edge.condition, label: null })
 expect(edge.target).toBe('b'); expect(w.emitted('apply')).toBeUndefined()
})
it('keeps string values unquoted and preserves boolean false', async () => {
 const w = panel(); expect((w.get('[data-testid="condition-left"]').element as HTMLTextAreaElement).value).toBe('x')
 await w.get('[data-testid="condition-right"]').setValue(false)
 expect(w.vm.captureDraft()?.patch.condition).toEqual({ op: 'eq', left: 'x', right: false })
})
