// @vitest-environment happy-dom
import { expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { mount } from '@vue/test-utils'
import { useFormSubmission } from '@/composables/useFormSubmission'

function host() {
  const visible = ref(false)
  const context = ref('provider-a')
  const loading = ref(false)
  const dialog = {
    open: vi.fn(() => { visible.value = true; loading.value = false }),
    setSubmitting: vi.fn((value: boolean) => { loading.value = value }),
  }
  const dialogRef = ref<typeof dialog | undefined>(dialog)
  let form!: ReturnType<typeof useFormSubmission>
  const wrapper = mount(defineComponent({
    setup() { form = useFormSubmission(dialogRef, visible, context); return () => h('div') },
  }))
  return { wrapper, visible, context, loading, dialog, dialogRef, form }
}

it.each(['reopen', 'external close', 'host change', 'unmount', 'controller replacement'] as const)('invalidates a submission synchronously on %s', action => {
  const h = host()
  h.form.open()
  const pending = h.form.begin()
  if (action === 'reopen') h.form.open()
  if (action === 'external close') { h.visible.value = false; h.visible.value = true }
  if (action === 'host change') h.context.value = 'provider-b'
  if (action === 'unmount') h.wrapper.unmount()
  if (action === 'controller replacement') h.dialogRef.value = { ...h.dialog }
  expect(pending.isCurrent()).toBe(false)
  const calls = h.dialog.setSubmitting.mock.calls.length
  pending.finish()
  expect(h.dialog.setSubmitting.mock.calls).toHaveLength(calls)
  if (action !== 'unmount') h.wrapper.unmount()
})
it('only finishes the latest submission even when the dialog stays open', () => {
  const h = host()
  h.form.open()
  const a = h.form.begin()
  const b = h.form.begin()
  a.finish()
  expect(h.loading.value).toBe(true)
  expect(a.isCurrent()).toBe(false)
  expect(b.isCurrent()).toBe(true)
  b.finish()
  expect(h.loading.value).toBe(false)
  h.wrapper.unmount()
})
it('does not consider an absent dialog controller a current submission', () => {
  const h = host()
  h.visible.value = true
  h.dialogRef.value = undefined
  h.form.open()
  expect(h.form.begin().isCurrent()).toBe(false)
  h.wrapper.unmount()
})
