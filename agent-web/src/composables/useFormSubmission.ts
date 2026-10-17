import { onBeforeUnmount, toValue, watch } from 'vue'
import type { Ref, WatchSource } from 'vue'

interface FormDialogController {
  open(data?: Record<string, unknown>): void
  setSubmitting(value: boolean): void
}

/** Scope HTTP completion effects to the form opening that initiated them. */
export function useFormSubmission(
  dialogRef: Readonly<Ref<FormDialogController | undefined>>,
  visible: WatchSource<boolean>,
  context?: WatchSource<unknown>,
) {
  let generation = 0
  const invalidate = () => { generation++ }
  watch(visible, value => { if (!value) invalidate() }, { flush: 'sync' })
  if (context) watch(context, invalidate, { flush: 'sync' })
  onBeforeUnmount(invalidate)

  return {
    open(data?: Record<string, unknown>): void {
      invalidate()
      dialogRef.value?.open(data)
    },
    begin() {
      const request = ++generation
      const dialog = dialogRef.value
      const isCurrent = () => dialog !== undefined && request === generation && dialogRef.value === dialog && toValue(visible)
      dialog?.setSubmitting(true)
      return {
        isCurrent,
        finish(): void { if (isCurrent()) dialog?.setSubmitting(false) },
      }
    },
  }
}
