// @vitest-environment happy-dom
import { expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { ref } from 'vue'
import WebAgentFormSection from '@/components/WebAgentFormSection.vue'

it('gives multiple field sections unique accessible names and associated descriptions', () => {
  const root = mount({ components: { WebAgentFormSection }, template: '<div><WebAgentFormSection title="基础信息" description="填写名称"><input /></WebAgentFormSection><WebAgentFormSection title="权限"><button>配置</button></WebAgentFormSection></div>' })
  const sections = root.findAll('section')
  expect(sections).toHaveLength(2)
  const ids = sections.map(section => section.attributes('aria-labelledby'))
  expect(ids[0]).toBeTruthy()
  expect(ids[0]).not.toBe(ids[1])
  expect(root.get('#' + ids[0]).text()).toBe('基础信息')
  expect(root.get('#' + ids[1]).text()).toBe('权限')
  expect(sections[0]!.text()).toContain('填写名称')
  expect(sections[0]!.find('input').exists()).toBe(true)
  root.unmount()
})
it('keeps an entered field mounted when its section title changes', async () => {
  const wrapper = mount({
    components: { WebAgentFormSection },
    props: ['title', 'description'],
    setup: () => ({ draft: ref('initial') }),
    template: '<WebAgentFormSection :title="title" :description="description"><input v-model="draft" /></WebAgentFormSection>',
  }, { props: { title: '基础信息' } })
  const input = wrapper.get('input')
  await input.setValue('local draft')
  await wrapper.setProps({ title: '编辑信息', description: '说明' })
  expect(wrapper.get('input').element).toBe(input.element)
  expect(input.element).toHaveProperty('value', 'local draft')
  expect(wrapper.get('h3').text()).toBe('编辑信息')
  wrapper.unmount()
})
