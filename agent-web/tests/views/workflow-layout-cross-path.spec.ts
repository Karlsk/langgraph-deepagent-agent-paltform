// @vitest-environment happy-dom
import { Window } from 'happy-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter, RouterLink } from 'vue-router'
import App from '@/App.vue'
import productionRouter from '@/router'
import { workflowMedia } from '../fixtures/workflow-media'
import WorkflowActionsV2 from '@/views/workflow/WorkflowActionsV2.vue'
import WorkflowExecuteDialog from '@/views/workflow/WorkflowExecuteDialog.vue'
import type { StreamEvent } from '@/types'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'
import { cloneWorkflow, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import descriptors from '../fixtures/node-descriptors.json'
import { layoutComponents } from '../fixtures/layout-components'
const api=vi.hoisted(()=>({getWorkflow:vi.fn(),getWorkflowCapabilities:vi.fn(),listNodeDescriptors:vi.fn(),listWorkflows:vi.fn(),saveWorkflow:vi.fn(),validateWorkflow:vi.fn(),listWorkflowRuns:vi.fn(),getWorkflowStatistics:vi.fn(),listWorkflowVersions:vi.fn(),streamTask:vi.fn(),fetchTaskStreamUpdates:vi.fn(),getWorkflowRunTree:vi.fn()}))
const confirm=vi.hoisted(()=>vi.fn())
vi.mock('@/api/workflow',()=>api)
vi.mock('element-plus',()=>({ElMessage:vi.fn(),ElMessageBox:{confirm}}))
vi.mock('@/composables/useAuth',()=>({bootstrap:vi.fn(),currentUser:()=>({id:1,email:'layout@example.test'}),logout:vi.fn(),hasUserToken:()=>true}))
vi.mock('@/utils/authStorage',async original=>({...await original<typeof import('@/utils/authStorage')>(),getUser:()=>({id:1})}))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue',()=>({default:{props:['nodes','edges','readonly'],template:'<div data-testid="layout-canvas" />'}}))
vi.mock('vue-router',async original=>{const r=await original<typeof import('vue-router')>();return {...r,createWebHistory:r.createMemoryHistory}})
vi.mock('echarts/core',()=>({init:()=>({setOption:vi.fn(),resize:vi.fn(),dispose:vi.fn()}),use:vi.fn()}))
vi.mock('echarts/charts',()=>({LineChart:{}}));vi.mock('echarts/components',()=>({GridComponent:{},TooltipComponent:{}}));vi.mock('echarts/renderers',()=>({CanvasRenderer:{}}))
enableAutoUnmount(afterEach)
let server:Record<string,WorkflowDefinitionV2DTO>
function doc(id:string):WorkflowDefinitionV2DTO{return {schema_version:'2',workflow_id:id,kind:'task',name:'Name '+id,description:'Original '+id,status:'draft',version:7,entry_point:'done',inputs:[{key:'question_'+id,type:'str',required:true,description:'',default:null}],outputs:[{key:'answer',type:'str',required:true,description:'',default:null}],features:{memory:null,streaming:false,timeout:30,allow_private_networks:false},config:{},secrets:{},state:{},max_cycles:10,nodes:[{key:'done',name:'Result',type:'output',inputs:{answer:'ok'},config:{},outputs:[{key:'answer',type:'str',required:true,description:'',default:null}],is_answer:false}],edges:[{source:'done',target:'END',condition:null,label:null}],ui_layout:{nodes:{done:{x:0,y:0}}}}}
function deferred<T>(){let resolve!:(v:T)=>void;let reject!:(e:unknown)=>void;const promise=new Promise<T>((a,b)=>{resolve=a;reject=b});return{promise,resolve,reject}}
async function renderAt(path:string){const router=createRouter({history:createMemoryHistory(),routes:productionRouter.options.routes});await router.push('/workflow');await router.push(path);await router.isReady();const wrapper=mount(App,{global:{plugins:[router],components:layoutComponents,stubs:{'router-link':RouterLink}}});await flushPromises();return{wrapper,router}}
beforeEach(()=>{vi.clearAllMocks();const w=new Window({url:'http://localhost'});vi.stubGlobal('localStorage',w.localStorage);vi.stubGlobal('sessionStorage',w.sessionStorage);server={A:doc('A'),B:doc('B')};api.getWorkflow.mockImplementation(async(id:string)=>cloneWorkflow(server[id]??doc(id)));api.getWorkflowCapabilities.mockResolvedValue({can_edit:true});api.listNodeDescriptors.mockResolvedValue(descriptors);api.listWorkflows.mockResolvedValue([{workflow_id:'A',name:'Name A',kind:'task',status:'draft',version:7,node_count:1,entry_point:'done'},{workflow_id:'B',name:'Name B',kind:'task',status:'draft',version:7,node_count:1,entry_point:'done'}]);api.validateWorkflow.mockImplementation(async({definition})=>({definition,catalog:{sys:[],input:[],config:[],state:[],nodes:{}},warnings:[]}));api.saveWorkflow.mockImplementation(async(id:string,d:WorkflowDefinitionV2DTO)=>(server[id]={...cloneWorkflow(d),version:8}));api.listWorkflowRuns.mockResolvedValue({items:[],total:0});api.listWorkflowVersions.mockResolvedValue({items:[],total:0});api.getWorkflowStatistics.mockResolvedValue({workflow_id:'A',days:7,labels:[],runs:[],active_users:[],token_cost:[],avg_runs_per_user:[],totals:{runs:0,active_users:0,token_cost:0,avg_runs_per_user:0}});confirm.mockRejectedValue('cancel')})
afterEach(()=>vi.unstubAllGlobals())
it('gives all four workflow pages one application identity and one global user menu',async()=>{
 const {wrapper,router}=await renderAt('/workflow/A/design')
 for(const section of ['design','api','logs','monitoring']){
  if(section!=='design'){await router.push('/workflow/A/'+section);await flushPromises()}
  expect(wrapper.findAll('.workflow-app-shell__side')).toHaveLength(1)
  expect(wrapper.findAll('button[aria-label="用户信息"]')).toHaveLength(1)
  expect(wrapper.findAll('nav[aria-label="工作流应用导航"]')).toHaveLength(1)
  expect(wrapper.find('.app-crumb-bar').exists()).toBe(false)
  expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('Name A')
  expect(wrapper.get('[data-testid="shell-nav-'+section+'"]').attributes('aria-current')).toBe('page')
 }
 expect(api.listWorkflows).not.toHaveBeenCalled();expect(api.getWorkflow).toHaveBeenCalledTimes(2)
})
it('keeps unsaved new auxiliary destinations disabled through failure and opens them only after canonical creation',async()=>{
 const {wrapper,router}=await renderAt('/workflow/new/design?workflowId=typed&name=New')
 const assertDisabled=()=>{for(const section of ['api','logs','monitoring']){const link=wrapper.get('[data-testid="shell-nav-'+section+'"]');expect(link.attributes('aria-disabled')).toBe('true');expect(link.attributes('href')).toBeUndefined()}expect(wrapper.text()).toContain('请先创建')}
 assertDisabled();await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify({...doc('typed'),name:'New',version:1}));assertDisabled()
 api.validateWorkflow.mockRejectedValueOnce(new Error('validation fails'));await wrapper.get('[data-testid="save-button"]').trigger('click');await flushPromises();assertDisabled();expect(router.currentRoute.value.name).toBe('workflow-new-design')
 await wrapper.get('[data-testid="save-button"]').trigger('click');await flushPromises()
 expect(router.currentRoute.value.name).toBe('workflow-design');expect(router.currentRoute.value.params.workflowId).toBe('typed');expect(wrapper.get('[data-testid="shell-nav-api"]').attributes('href')).toBe('/workflow/typed/api');expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('New');expect(wrapper.get('.workflow-app-shell__sub').text()).toContain('v8')
})
it('reuses the designer across IDs and accepts only the current saved identity',async()=>{
 const {wrapper,router}=await renderAt('/workflow/A/design');const editor=wrapper.findComponent(WorkflowDesignerView).element
 await router.push('/workflow/B/design');await flushPromises();expect(wrapper.findComponent(WorkflowDesignerView).element).toBe(editor);expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('Name B')
 await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify({...doc('B'),name:'Edited B'}));await wrapper.get('[data-testid="save-button"]').trigger('click');await flushPromises();expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('Edited B');expect(wrapper.get('.workflow-app-shell__sub').text()).toContain('v8')
})
it('cancels dirty departures from top navigation, application navigation and browser back without resetting text',async()=>{
 const {wrapper,router}=await renderAt('/workflow/A/design?origin=keep#panel');await wrapper.get('[data-testid="workflow-json"]').setValue('{"unfinished"');const editor=wrapper.findComponent(WorkflowDesignerView).element
 for(const selector of ['nav[aria-label="平台导航"] a[href="/workflow"]','[data-testid="shell-nav-api"]']){await wrapper.get(selector).trigger('click');await flushPromises();expect(router.currentRoute.value.fullPath).toBe('/workflow/A/design?origin=keep#panel');expect(wrapper.get('[data-testid="workflow-json"]').element).toHaveProperty('value','{"unfinished"');expect(wrapper.findComponent(WorkflowDesignerView).element).toBe(editor)}
 router.back();await vi.waitFor(()=>expect(confirm).toHaveBeenCalledTimes(3));await flushPromises();expect(router.currentRoute.value.name).toBe('workflow-design');expect(wrapper.get('[data-testid="workflow-json"]').element).toHaveProperty('value','{"unfinished"')
})
it('API ID reuse rejects late A definition, error and loading completion',async()=>{
 const old=deferred<WorkflowDefinitionV2DTO>();api.getWorkflow.mockImplementation((id:string)=>id==='A'?old.promise:Promise.resolve(doc('B')))
 const {wrapper,router}=await renderAt('/workflow/A/api');await router.push('/workflow/B/api');await flushPromises();expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('Name B');expect(wrapper.get('[data-testid="api-inputs"]').text()).toContain('question_B')
 old.resolve(doc('A'));await flushPromises();expect(wrapper.get('[data-testid="api-curl-task"]').text()).toContain('/workflows/B/tasks');expect(wrapper.get('[data-testid="api-inputs"]').text()).not.toContain('question_A');expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('Name B')
})
it('shares read-only identity and preserves unknown status rather than inventing metadata',async()=>{
 api.listWorkflows.mockResolvedValue([{workflow_id:'A',name:'Summary A',node_count:1,entry_point:'done'}]);const {wrapper,router}=await renderAt('/workflow/A/logs');expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('Summary A');expect(wrapper.get('.workflow-app-shell__sub').text()).toContain('状态未知');expect(wrapper.get('.workflow-app-shell__sub').text()).toContain('版本未知')
 await router.push('/workflow/A/monitoring');await flushPromises();expect(api.listWorkflows).toHaveBeenCalledTimes(1);expect(api.getWorkflow).not.toHaveBeenCalled()
})
it.each([
 ['/workflow/new/design','新建工作流','任务型'],
 ['/workflow/new/design?name=新流程&kind=chat','新流程','对话型'],
 ['/workflow/new/design?name=仅名称','仅名称','任务型'],
 ['/workflow/new/design?name=x&name=y&workflowId=a&workflowId=b','新建工作流','任务型'],
])('projects new document query identity in the single sidebar: %s',async(path,title,kind)=>{
 const {wrapper}=await renderAt(path);expect(wrapper.get('[data-testid="shell-title"]').text()).toBe(title);expect(wrapper.get('.workflow-app-shell__sub').text()).toContain(kind);expect(wrapper.get('[data-testid="shell-nav-api"]').attributes('aria-disabled')).toBe('true');expect(api.getWorkflow).not.toHaveBeenCalled()
})
it('ignores an old API failure while the current request is still loading',async()=>{
 const a=deferred<WorkflowDefinitionV2DTO>();const b=deferred<WorkflowDefinitionV2DTO>();api.getWorkflow.mockImplementation((id:string)=>id==='A'?a.promise:b.promise)
 const {wrapper,router}=await renderAt('/workflow/A/api');await router.push('/workflow/B/api');await flushPromises();a.reject(new Error('old failure'));await flushPromises();expect(wrapper.find('[data-testid="api-error"]').exists()).toBe(false);expect(wrapper.text()).toContain('加载中');b.resolve(doc('B'));await flushPromises();expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('Name B');expect(wrapper.get('[data-testid="api-inputs"]').text()).toContain('question_B')
})

it('keeps designer, actions, running dialog and stream alive through navigation and breakpoint changes',async()=>{
 const media=workflowMedia(false)
 let onFrame!: (event:StreamEvent)=>void
 let finish!:()=>void
 api.streamTask.mockImplementation((_id,_inputs,frame)=>{onFrame=frame;return new Promise<void>(resolve=>{finish=resolve})})
 const {wrapper}=await renderAt('/workflow/A/design')
 await wrapper.get('[data-testid="open-task"]').trigger('click');await flushPromises()
 await wrapper.get('[data-testid="task-input-question_A"]').setValue('test')
 await wrapper.get('[data-testid="run-task"]').trigger('click');await flushPromises()
 onFrame({type:'task_init',task_id:'t',seq:0,run_id:'root',workflow_version:7})
 const designer=wrapper.findComponent(WorkflowDesignerView).vm.$.uid
 const actions=wrapper.findComponent(WorkflowActionsV2).vm.$.uid
 const dialog=wrapper.findComponent(WorkflowExecuteDialog).vm.$.uid
 const requests=api.getWorkflow.mock.calls.length
 for(const wide of [false,true,false]){
  media.resize(wide);await flushPromises()
  if(!wide){await wrapper.get('[aria-label="打开工作流导航"]').trigger('click');await flushPromises();await wrapper.get('[data-testid="workflow-navigation-close"]').trigger('click')}
  await flushPromises()
  expect(wrapper.findComponent(WorkflowDesignerView).vm.$.uid).toBe(designer);expect(wrapper.findComponent(WorkflowActionsV2).vm.$.uid).toBe(actions);expect(wrapper.findComponent(WorkflowExecuteDialog).vm.$.uid).toBe(dialog)
 }
 expect(api.getWorkflow).toHaveBeenCalledTimes(requests);expect(api.streamTask).toHaveBeenCalledTimes(1)
 onFrame({type:'task_result',task_id:'t',seq:1,run_id:'root',workflow_version:7,outputs:{answer:'continued'},duration_ms:10});onFrame({type:'done',task_id:'t',seq:2,status:'success'});finish();await flushPromises();expect(wrapper.text()).toContain('continued')
 const raw=wrapper.get('[data-testid="workflow-json"]');await raw.setValue('{unfinished');const element=raw.element
 await wrapper.get('[aria-label="打开工作流导航"]').trigger('click');await flushPromises();await wrapper.get('[data-testid="shell-nav-api"]').trigger('click');await flushPromises();expect(wrapper.get('aside').attributes('aria-modal')).toBe('true');await wrapper.get('[data-testid="workflow-navigation-close"]').trigger('click');await flushPromises();expect(wrapper.get('[data-testid="workflow-json"]').element).toBe(element);expect(raw.element).toHaveProperty('value','{unfinished')
})
it('restores saved identity after confirming discard, while cancellation retains the draft identity',async()=>{
 const {wrapper,router}=await renderAt('/workflow/A/design')
 await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify({...doc('A'),name:'Discarded edit'}));expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('Discarded edit')
 await router.push('/workflow/A/logs');await flushPromises();expect(router.currentRoute.value.name).toBe('workflow-design');expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('Discarded edit')
 confirm.mockResolvedValueOnce('confirm');await router.push('/workflow/A/logs');await flushPromises();expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('Name A');await router.push('/workflow/A/monitoring');await flushPromises();expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('Name A');expect(api.listWorkflows).not.toHaveBeenCalled()
})
it('continues projecting edits after new-to-saved route reuse',async()=>{
 const {wrapper,router}=await renderAt('/workflow/new/design?workflowId=created&name=New')
 await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify(doc('created')));await wrapper.get('[data-testid="save-button"]').trigger('click');await flushPromises();expect(router.currentRoute.value.name).toBe('workflow-design')
 await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify({...server.created!,name:'New edit after creation'}));expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('New edit after creation')
})
