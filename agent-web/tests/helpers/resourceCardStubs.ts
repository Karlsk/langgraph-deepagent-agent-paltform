import { defineComponent, h, inject, provide } from 'vue'

const commandKey = Symbol('resource-menu-command')
/** Replace vendor boundaries only; real cards, event guards and page handlers still run. */
export const resourceCardStubs = {
  ElDropdown: defineComponent({
    name: 'ElDropdown', emits: ['command'],
    setup(_, { emit, slots }) {
      provide(commandKey, (key: unknown) => emit('command', key))
      return () => h('div', [slots.default?.(), slots.dropdown?.()])
    },
  }),
  ElDropdownMenu: defineComponent({ setup(_, { slots }) { return () => h('ul', slots.default?.()) } }),
  ElDropdownItem: defineComponent({
    name: 'ElDropdownItem', props: { command: [String, Number, Object], disabled: Boolean, title: String },
    setup(props, { slots }) {
      const pick = inject<(key: unknown) => void>(commandKey)!
      return () => h('button', { type: 'button', disabled: props.disabled, title: props.title, onClick: () => { if (!props.disabled) pick(props.command) } }, slots.default?.())
    },
  }),
  ElDialog: defineComponent({
    name: 'ElDialog', props: { modelValue: Boolean, title: String },
    setup(props, { slots }) { return () => props.modelValue ? h('div', { role: 'dialog', 'aria-label': props.title }, [slots.default?.(), slots.footer?.()]) : null },
  }),
}
