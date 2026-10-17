// @vitest-environment happy-dom
import { beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import type { Component } from 'vue'
import WebAgentTable from '@/components/WebAgentTable.vue'
import { listAgentAppsPage } from '@/api/agentapps'
import { listMcpServersPage } from '@/api/mcp'
import { listSkillsPage } from '@/api/assets'
import { listSubAgentsPage } from '@/api/subagents'
import { listProvidersPage } from '@/api/provider'
import { listPermissionGroupsPage } from '@/api/permission-groups'
import { listSessions } from '@/api/sessions'

const request = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn(), del: vi.fn() }))
vi.mock('@/utils/request', () => request)
const pager = defineComponent({
  name: 'ElPagination', props: ['currentPage', 'pageSize', 'total'],
  emits: ['current-change', 'size-change'], setup: () => () => h('div'),
})
beforeEach(() => {
  request.get.mockReset().mockImplementation(async (_url, config) => ({ items: [], total: 40, page: config.params.page, pageSize: config.params.pageSize }))
})
it.each([
  [listAgentAppsPage, '/apps/page'], [listMcpServersPage, '/mcp-servers/page'],
  [listSkillsPage, '/skills/page'], [listSubAgentsPage, '/subagents/page'],
  [listProvidersPage, '/providers/page'], [listPermissionGroupsPage, '/permission-groups/page'],
] as const)('preserves server projection through the real table for %s', async (api, path) => {
  const wrapper = mount(WebAgentTable as Component, {
    props: { columns: [], api, query: { keyword: 'wanted', unsupported: 'must-not-send', engine: 'workflow' } },
    global: { stubs: { ElTable: true, ElTableColumn: true, ElPagination: pager, ElEmpty: true }, directives: { loading: () => undefined } },
  })
  await flushPromises()
  expect(request.get).toHaveBeenLastCalledWith(path, { params: { page: 1, pageSize: 10, keyword: 'wanted' } })
  wrapper.findComponent(pager).vm.$emit('current-change', 2)
  await flushPromises()
  expect(request.get).toHaveBeenLastCalledWith(path, { params: { page: 2, pageSize: 10, keyword: 'wanted' } })
  expect(request.get).toHaveBeenCalledTimes(2)
  wrapper.unmount()
})
it('preserves Chat agentAppId to wire agent_app_id without sending keyword', async () => {
  const wrapper = mount(WebAgentTable as Component, {
    props: { columns: [], api: listSessions, query: { agentAppId: 7, keyword: 'not-supported' } },
    global: { stubs: { ElTable: true, ElTableColumn: true, ElPagination: pager, ElEmpty: true }, directives: { loading: () => undefined } },
  })
  await flushPromises()
  expect(request.get).toHaveBeenCalledExactlyOnceWith('/sessions', { params: { page: 1, pageSize: 10, agent_app_id: 7 } })
  await wrapper.setProps({ query: { agentAppId: 9 } })
  await flushPromises()
  expect(request.get).toHaveBeenLastCalledWith('/sessions', { params: { page: 1, pageSize: 10, agent_app_id: 9 } })
  wrapper.unmount()
})
