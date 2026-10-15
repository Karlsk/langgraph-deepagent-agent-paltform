import type { VueWrapper } from '@vue/test-utils'
import BoundValueField from '@/views/workflow/panel/BoundValueField.vue'

export function bindingField(wrapper: VueWrapper, testId: string) {
  const field = wrapper.findAllComponents(BoundValueField).find(item => item.props('testId') === testId)
  if (!field) throw new Error(`binding_field_missing:${testId}`)
  return field
}

/** Follow the explicit advanced JSON action when a test edits a whole typed value. */
export async function advancedEditor(wrapper: VueWrapper, testId: string): Promise<void> {
  await bindingField(wrapper, testId).get('[data-testid="binding-mode"]').setValue('json')
}
export async function advancedValue(wrapper: VueWrapper, testId: string, raw: string): Promise<void> {
  await advancedEditor(wrapper, testId)
  await wrapper.get(`[data-testid="${testId}"]`).setValue(raw)
}
