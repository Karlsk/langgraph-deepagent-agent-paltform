// @vitest-environment happy-dom
import { beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter, RouterLink, RouterView } from 'vue-router'
import AgentAppOverview from '@/views/agent/AgentAppOverview.vue'
import { appRow } from '../fixtures/application-cards'
import { resourceCardStubs } from '../helpers/resourceCardStubs'

const api = vi.hoisted(() => ({ listAgentApps:vi.fn(),listWorkflows:vi.fn() }))
vi.mock('@/api/agentapps',()=>({listAgentApps:api.listAgentApps}))
vi.mock('@/api/workflow',()=>({listWorkflows:api.listWorkflows}))
const Button=defineComponent({props:['disabled'],emits:['click'],setup(props,{slots,emit}){return()=>h('button',{disabled:props.disabled,onClick:()=>emit('click')},slots.default?.())}})
beforeEach(()=>{
  vi.clearAllMocks()
  api.listAgentApps.mockReset().mockResolvedValue([appRow({id:101,name:'same-name',engine:'workflow',workflow_id:'wf-valid',workflow_version:2,version:9,status:'published'}),appRow({id:102,name:'same-name',engine:'workflow',workflow_id:'gone',workflow_version:4}),appRow({id:103,name:'blank',engine:'workflow',workflow_id:null}),appRow({id:104,name:'agent'})])
  api.listWorkflows.mockReset().mockResolvedValue([{workflow_id:'wf-valid',name:'same-name',kind:'chat',version:7,status:'draft',node_count:2,entry_point:'init'}])
})
async function page(){
  const router=createRouter({history:createMemoryHistory(),routes:[{path:'/agentapp',component:AgentAppOverview},{path:'/agent',component:{template:'<p>Agent管理</p>'}},{path:'/workflow/:workflowId/design',name:'workflow-design',component:{template:'<p>当前图</p>'}}]})
  await router.push('/agentapp');await router.isReady()
  const wrapper=mount(RouterView,{global:{plugins:[router],stubs:{...resourceCardStubs,'router-link':RouterLink,ElButton:Button,ElInput:true,ElTable:true,ElTableColumn:true,ElEmpty:true},directives:{loading:()=>undefined}}})
  await flushPromises();return{wrapper,router}
}
it('opens only the exact bound workflow, without substituting pin2 for graph7 or injecting query',async()=>{
  const {wrapper,router}=await page()
  const card=wrapper.get('[data-testid="app-card-101"]')
  expect(card.text()).toContain('应用 v9')
  expect(card.text()).toContain('工作流 pin v2')
  await card.get('button[aria-label="管理：same-name"]').trigger('click');await flushPromises()
  expect(router.currentRoute.value.name).toBe('workflow-design')
  expect(router.currentRoute.value.params).toEqual({workflowId:'wf-valid'})
  expect(router.currentRoute.value.query).toEqual({})
  expect(api.listWorkflows).toHaveBeenCalledTimes(1)
  expect(api.listAgentApps).toHaveBeenCalledTimes(1)
  wrapper.unmount()
})
it('explains missing and empty bindings without guessing a same-name workflow',async()=>{
  const {wrapper,router}=await page()
  const missing=wrapper.get('[data-testid="app-card-102"]');const blank=wrapper.get('[data-testid="app-card-103"]')
  expect(missing.text()).toContain('工作流不存在')
  expect(blank.text()).toContain('未绑定工作流')
  expect(missing.text()).toContain('修正绑定')
  expect(missing.get('button[aria-label^="管理："]').attributes('disabled')).toBeDefined()
  await missing.get('button[aria-label^="管理："]').trigger('click')
  expect(router.currentRoute.value.path).toBe('/agentapp')
  expect(api.listWorkflows).toHaveBeenCalledTimes(1)
  wrapper.unmount()
})
it('routes deepagents to the existing list without invented selection metadata',async()=>{
  const {wrapper,router}=await page()
  await wrapper.get('[data-testid="app-card-104"] button[aria-label="管理：agent"]').trigger('click');await flushPromises()
  expect(router.currentRoute.value.path).toBe('/agent')
  expect(router.currentRoute.value.query).toEqual({})
  wrapper.unmount()
})
it('uses management links for readonly creation and exposes no write actions',async()=>{
  const {wrapper,router}=await page()
  const links=wrapper.findAll('a[href="/agent"]')
  expect(links.length).toBeGreaterThan(0)
  expect(wrapper.findAll('button').some(button=>['发布','编辑','删除'].includes(button.text()))).toBe(false)
  await links[0]!.trigger('click');await flushPromises()
  expect(router.currentRoute.value.path).toBe('/agent')
  wrapper.unmount()
})
