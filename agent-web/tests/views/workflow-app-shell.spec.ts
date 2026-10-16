// @vitest-environment happy-dom
import { afterEach, expect, it } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import { RouterLink, createMemoryHistory, createRouter } from 'vue-router'
import WorkflowAppShell from '@/views/workflow/WorkflowAppShell.vue'
import type { WorkflowAppIdentity, WorkflowAppSection } from '@/composables/useWorkflowAppIdentity'
enableAutoUnmount(afterEach)
const identity: WorkflowAppIdentity = { workflowId: 'wf-alpha', name: 'Alpha 巡检', kind: 'task', status: 'published', version: 4 }
async function render(overrides: Partial<WorkflowAppIdentity> = {}, active: WorkflowAppSection = 'logs', isNew = false) {
 const router = createRouter({history:createMemoryHistory(),routes:[{path:'/workflow',name:'workflow',component:{template:'<div />'}},...(['design','api','logs','monitoring'] as const).map(section=>({path:'/workflow/:workflowId/'+section,name:'workflow-'+section,component:{template:'<div />'}}))]})
 await router.push('/workflow/wf-alpha/'+active+'?origin=keep#panel')
 await router.isReady()
 return mount(WorkflowAppShell,{props:{identity:{...identity,...overrides},active,isNew},global:{plugins:[router],stubs:{'router-link':RouterLink}},slots:{default:'<p class="slot-probe">内容</p>'}})
}
it('shows current document identity without fetching data',async()=>{const w=await render();expect(w.get('[data-testid="shell-title"]').text()).toBe('Alpha 巡检');expect(w.text()).toContain('任务型 · 已发布 · v4')})
it('shows chat draft identity',async()=>{const w=await render({kind:'chat',status:'draft',version:1});expect(w.text()).toContain('对话型 · 草稿 · v1')})
it('falls back to ID and explicit unknown metadata without blocking content',async()=>{const w=await render({name:null,kind:null,status:null,version:null});expect(w.get('[data-testid="shell-title"]').text()).toBe('wf-alpha');expect(w.text()).toContain('类型未知 · 状态未知 · 版本未知');expect(w.get('.slot-probe').text()).toBe('内容')})
it('updates title and canonical version from props',async()=>{const w=await render();await w.setProps({identity:{...identity,name:'Saved',version:8}});expect(w.get('[data-testid="shell-title"]').text()).toBe('Saved');expect(w.text()).toContain('v8')})
it('retains current fullPath and exposes all other original destinations',async()=>{const w=await render();for(const section of ['design','api','monitoring'])expect(w.get('[data-testid="shell-nav-'+section+'"]').attributes('href')).toBe('/workflow/wf-alpha/'+section);expect(w.get('[data-testid="shell-nav-logs"]').attributes('href')).toBe('/workflow/wf-alpha/logs?origin=keep#panel');expect(w.get('[data-testid="shell-back"]').attributes('href')).toBe('/workflow')})
it('marks only current destination with aria-current',async()=>{const w=await render({},'api');expect(w.get('[data-testid="shell-nav-api"]').attributes('aria-current')).toBe('page');expect(w.get('[data-testid="shell-nav-logs"]').attributes('aria-current')).toBeUndefined()})
it('new workflows explain disabled auxiliary destinations without hrefs',async()=>{const w=await render({workflowId:null,name:null},'design',true);expect(w.get('[data-testid="shell-title"]').text()).toBe('新建工作流');expect(w.text()).toContain('尚未创建');expect(w.text()).toContain('请先创建');for(const section of ['api','logs','monitoring']){expect(w.get('[data-testid="shell-nav-'+section+'"]').attributes('aria-disabled')).toBe('true');expect(w.get('[data-testid="shell-nav-'+section+'"]').attributes('href')).toBeUndefined()}})
