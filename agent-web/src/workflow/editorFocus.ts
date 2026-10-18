/** Includes teleported dialogs; hidden or inert owners do not block the editor. */
export function hasVisibleWorkflowDialog(): boolean {
  return Array.from(document.querySelectorAll('[role="dialog"]')).some(dialog => {
    let element: Element | null = dialog
    while (element) {
      const style = getComputedStyle(element)
      if (element.hasAttribute('hidden') || element.hasAttribute('inert') || element.getAttribute('aria-hidden') === 'true' || style.display === 'none' || style.visibility === 'hidden') return false
      element = element.parentElement
    }
    return true
  })
}
