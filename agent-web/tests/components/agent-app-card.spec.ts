// @vitest-environment happy-dom
import { expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import AgentAppCard from '@/views/agent/AgentAppCard.vue'
import { appRow } from '../fixtures/application-cards'
import { resourceCardStubs } from '../helpers/resourceCardStubs'

function card(extra = {}) {
  return mount(AgentAppCard, { props: { app: appRow(), mode: 'manage', ...extra }, global: { stubs: resourceCardStubs } })
}
it('projects safe Agent metadata without leaking system prompt into text or title', () => {
  const wrapper = card({ app: appRow({ model: 'provider/model', skill_names: ['s1'], subagent_names: ['a1'], mcp_server_names: ['m1'] }) })
  expect(wrapper.text()).toContain('AgentApp')
  expect(wrapper.text()).toContain('暂无描述')
  expect(wrapper.text()).toContain('provider/model')
  expect(wrapper.text()).toContain('1 技能 · 1 子代理')
  expect(wrapper.text()).toContain('1 MCP')
  expect(wrapper.html()).not.toContain('private-system-prompt-marker')
  wrapper.unmount()
})
it('distinguishes App version from workflow pin and does not show deepagents bindings', () => {
  const wrapper = card({ app: appRow({ engine: 'workflow', workflow_id: 'wf-long', workflow_version: 2, version: 8, model: 'must-not-display' }) })
  expect(wrapper.text()).toContain('应用 v8')
  expect(wrapper.text()).toContain('工作流 pin v2')
  expect(wrapper.text()).toContain('wf-long')
  expect(wrapper.text()).not.toContain('must-not-display')
  wrapper.unmount()
})
it('shows an unpinned workflow binding without inventing a pin', () => {
  const wrapper = card({ app: appRow({ engine: 'workflow', workflow_id: null, workflow_version: null }) })
  expect(wrapper.text()).toContain('未钉选')
  expect(wrapper.text()).toContain('未绑定工作流')
  wrapper.unmount()
})
it('overview primary is read-only navigation with no writing menu', async () => {
  const wrapper = card({ mode: 'overview' })
  expect(wrapper.find('button[aria-label="管理：app-1"]').exists()).toBe(true)
  await wrapper.get('button[aria-label="管理：app-1"]').trigger('click')
  expect(wrapper.emitted('open')).toHaveLength(1)
  expect(wrapper.emitted('edit')).toBeUndefined()
  expect(wrapper.text()).not.toContain('删除')
  expect(wrapper.text()).not.toContain('发布')
  wrapper.unmount()
})
it('manage primary edits while menu actions remain isolated', async () => {
  const wrapper = card()
  expect(wrapper.find('button[aria-label="编辑：app-1"]').exists()).toBe(true)
  await wrapper.get('button[aria-label="编辑：app-1"]').trigger('click')
  for (const [label, event] of [['发布', 'publish'], ['删除', 'remove']]) {
    await wrapper.findAll('button').find(button => button.text() === label)!.trigger('click')
    expect(wrapper.emitted(event!)).toHaveLength(1)
  }
  expect(wrapper.emitted('edit')).toHaveLength(1)
  wrapper.unmount()
})
it('disables default deletion with a reason and pending publication', () => {
  const wrapper = card({ app: appRow({ name: 'default' }), publishing: true })
  const remove = wrapper.findAll('button').find(button => button.text() === '删除')!
  const publish = wrapper.findAll('button').find(button => button.text().startsWith('发布'))!
  expect(remove).toBeDefined()
  expect(remove.attributes('disabled')).toBeDefined()
  expect(remove.attributes('title')).toContain('系统')
  expect(publish.attributes('disabled')).toBeDefined()
  wrapper.unmount()
})
