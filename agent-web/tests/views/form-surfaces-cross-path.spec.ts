// @vitest-environment happy-dom
import { expect, it } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import WebAgentFormDialog from '@/components/WebAgentFormDialog.vue'
import WebAgentFormSection from '@/components/WebAgentFormSection.vue'

// Exercise native value bindings across presentation sections, using the real shared model.
// These doubles provide validation/lifecycle only; browser checks prove Element Plus layout.
const Dialog = defineComponent({
  props: ['modelValue'], emits: ['close', 'update:modelValue'],
  setup: (_, { slots }) => () => h('div', [slots.default?.(), slots.footer?.()]),
})
const Form = defineComponent({
  setup(_, { slots, expose }) {
    expose({ validate: async () => true, clearValidate: () => undefined })
    return () => h('form', slots.default?.())
  },
})
const Button = defineComponent({
  setup: (_, { slots }) => () => h('button', slots.default?.()),
})
function mountEditor() {
  return mount(defineComponent({
    components: { WebAgentFormDialog, WebAgentFormSection },
    setup: () => ({ visible: ref(true), extra: ref(true), saved: ref<unknown>(null) }),
    template: `<WebAgentFormDialog ref="dialog" v-model="visible" title="原生字段" @submit="saved = $event">
      <template #default="{ form }">
        <WebAgentFormSection title="基础信息"><input aria-label="数值" type="number" v-model.number="form.count"><input aria-label="布尔" type="checkbox" v-model="form.enabled"></WebAgentFormSection>
        <WebAgentFormSection v-if="extra" title="高级"><textarea aria-label="JSON" v-model="form.json"></textarea><select aria-label="空值" v-model="form.empty"><option :value="null">空</option></select></WebAgentFormSection>
      </template>
    </WebAgentFormDialog>`,
  }), { global: { stubs: { ElDialog: Dialog, ElForm: Form, ElButton: Button } } })
}

it('keeps zero, false, null and literal JSON input across section visibility and submit', async () => {
  const wrapper = mountEditor()
  const dialog = wrapper.getComponent(WebAgentFormDialog)
  const json = '{"text":"no automatic parsing","value":0}'
  dialog.vm.open({ count: 8, enabled: true, empty: null, json: '{}' })
  await wrapper.get('input[type="number"]').setValue('0')
  await wrapper.get('input[type="checkbox"]').setValue(false)
  await wrapper.get('textarea').setValue(json)
  wrapper.vm.extra = false
  await flushPromises()
  wrapper.vm.extra = true
  await flushPromises()
  expect(wrapper.get('textarea').element).toHaveProperty('value', json)
  await wrapper.findAll('button')[1]!.trigger('click')
  await flushPromises()
  expect(wrapper.vm.saved).toEqual({ count: 0, enabled: false, empty: null, json })
  wrapper.unmount()
})

it('restores the initial cross-section snapshot on cancel while retaining the exposed model', async () => {
  const wrapper = mountEditor()
  const dialog = wrapper.getComponent(WebAgentFormDialog)
  const original = { count: 0, enabled: false, empty: null, json: '{"nested":[]}' }
  dialog.vm.open(original)
  const form = dialog.vm.getForm()
  await wrapper.get('textarea').setValue('unfinished JSON {')
  await wrapper.findAll('button')[0]!.trigger('click')
  wrapper.getComponent(Dialog).vm.$emit('close')
  await flushPromises()
  expect(form).toEqual(original)
  dialog.vm.open({ count: 2, enabled: true, empty: null, json: '{}' })
  await flushPromises()
  expect(dialog.vm.getForm()).toBe(form)
  expect(wrapper.get('textarea').element).toHaveProperty('value', '{}')
  wrapper.unmount()
})
