import { defineComponent, h, inject, provide } from 'vue'

/** 透传 stub：只渲染默认插槽，阻断真实 EP 组件渲染 */
function passThrough(name: string) {
  return defineComponent({
    name,
    inheritAttrs: false,
    setup(_, { slots }) {
      return () => h('div', { class: `${name.toLowerCase()}-stub` }, slots.default?.())
    },
  })
}

/** el-dropdown stub：item 点击经 provide/inject 冒泡 command */
const COMMAND_KEY = Symbol('app-shell-dropdown-command')

const ElDropdownStub = defineComponent({
  name: 'ElDropdown',
  emits: ['command'],
  setup(_, { emit, slots }) {
    provide(COMMAND_KEY, (command: string, event: MouseEvent) => emit('command', command, undefined, event))
    return () =>
      h('div', { class: 'el-dropdown-stub' }, [
        slots.default ? slots.default() : undefined,
        slots.dropdown ? slots.dropdown() : undefined,
      ])
  },
})

const ElDropdownMenuStub = defineComponent({
  name: 'ElDropdownMenu',
  setup(_, { slots }) {
    return () => h('div', { class: 'el-dropdown-menu-stub' }, slots.default?.())
  },
})

const ElDropdownItemStub = defineComponent({
  name: 'ElDropdownItem',
  props: { command: String, disabled: Boolean },
  setup(props, { slots }) {
    const emitCommand = inject<(command: string, event: MouseEvent) => void>(COMMAND_KEY)
    return () =>
      h(
        'button',
        {
          class: 'el-dropdown-item-stub',
          disabled: props.disabled,
          onClick: (event: MouseEvent) => { if (!event.defaultPrevented) emitCommand?.(props.command ?? '', event) },
        },
        slots.default?.(),
      )
  },
})

/** ElSubMenu 需同时渲染 #title 与默认插槽 */
const ElSubMenuStub = defineComponent({
  name: 'ElSubMenu',
  setup(_, { slots }) {
    return () =>
      h('div', { class: 'el-sub-menu-stub' }, [
        slots.title ? slots.title() : undefined,
        slots.default ? slots.default() : undefined,
      ])
  },
})

export const layoutComponents = {
        ElContainer: passThrough('ElContainer'),
        ElAside: passThrough('ElAside'),
        ElHeader: passThrough('ElHeader'),
        ElMain: passThrough('ElMain'),
        ElMenu: passThrough('ElMenu'),
        ElMenuItem: passThrough('ElMenuItem'),
        ElSubMenu: ElSubMenuStub,
        ElIcon: passThrough('ElIcon'),
        ElAvatar: passThrough('ElAvatar'),
        ElBreadcrumb: passThrough('ElBreadcrumb'),
        ElBreadcrumbItem: passThrough('ElBreadcrumbItem'),
        ElDropdown: ElDropdownStub,
        ElDropdownMenu: ElDropdownMenuStub,
        ElDropdownItem: ElDropdownItemStub,
      }
