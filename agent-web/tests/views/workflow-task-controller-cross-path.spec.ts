// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { useRoute } from 'vue-router'
import Designer from '@/views/workflow/WorkflowDesignerView.vue'
import Canvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import Actions from '@/views/workflow/WorkflowActionsV2.vue'
import Execute from '@/views/workflow/WorkflowExecuteDialog.vue'
import Workspace from '@/views/workflow/WorkflowWorkspace.vue'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import descriptors from '../fixtures/node-descriptors.json'
import type { StreamEvent } from '@/types'
const api=vi.hoisted(()=>({getWorkflow:vi.fn(),listNodeDescriptors:vi.fn(),validateWorkflow:vi.fn(),saveWorkflow:vi.fn(),streamTask:vi.fn(),fetchTaskStreamUpdates:vi.fn(),getWorkflowRunTree:vi.fn(),getWorkflowRun:vi.fn()}))
vi.mock('@/api/workflow',()=>api)
vi.mock('@/utils/authStorage',async original=>({...await original<typeof import('@/utils/authStorage')>(),getUser:()=>({id:5})}))
vi.mock('element-plus',()=>({ElMessage:Object.assign(vi.fn(),{warning:vi.fn()}),ElMessageBox:{confirm:vi.fn().mockRejectedValue('cancel')}}))
vi.mock('vue-router',async()=>{const {reactive}=await import('vue');const route=reactive({name:'workflow-design',params:{workflowId:'rich'},query:{}});return {useRoute:()=>route,useRouter:()=>({replace:vi.fn()}),onBeforeRouteLeave:vi.fn(),onBeforeRouteUpdate:vi.fn()}})
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue',()=>({default:{methods:{focusNode:vi.fn()},props:['nodes','edges','readonly','executions','selectedExecutionKey'],template:'<div><slot name="branches" /></div>'}}))
const wrappers:VueWrapper[]=[]
let receive:(e:StreamEvent)=>void
beforeEach(()=>{vi.clearAllMocks();sessionStorage.clear();useRoute().params.workflowId='rich';api.getWorkflow.mockImplementation(async id=>({...cloneWorkflow(richWorkflow),workflow_id:id}));api.listNodeDescriptors.mockResolvedValue(descriptors);api.getWorkflowRunTree.mockResolvedValue([]);api.fetchTaskStreamUpdates.mockResolvedValue({events:[],replay_state:'pending',status:'running'});api.streamTask.mockImplementation(async (_id,_inputs,cb)=>{receive=cb;cb({type:'task_init',seq:0,task_id:'task',run_id:'root',workflow_version:8});return new Promise(()=>{})})})
afterEach(()=>{wrappers.splice(0).forEach(w=>w.unmount());document.body.innerHTML='';vi.useRealTimers()})
async function render(){const w=mount(Designer,{attachTo:document.body,global:{stubs:{ElDialog:{props:['modelValue'],template:'<section v-show="modelValue"><slot /><slot name="footer" /></section>'}}}});wrappers.push(w);await flushPromises();return w}
async function start(w:VueWrapper){await w.get('[data-testid="open-task"]').trigger('click');await flushPromises();await w.get('[data-testid="task-input-query"]').setValue('{"text":"keep"}');await w.get('[data-testid="run-task"]').trigger('click');await flushPromises()}
it('hides the designer Task view without aborting, then receives into the same page-owned task',async()=>{
 const w=await render();await start(w);const signal=api.streamTask.mock.calls[0][3] as AbortSignal
 w.getComponent(Workspace).vm.$emit('update:rightOpen',false);await flushPromises();expect(signal.aborted).toBe(false)
 w.getComponent(Canvas).vm.$emit('select-node','fetch');await flushPromises()
 receive({type:'task_result',seq:1,task_id:'task',run_id:'root',workflow_version:8,outputs:{answer:'while hidden'}});receive({type:'done',seq:2,task_id:'task',status:'success'})
 await w.get('[data-testid="open-task"]').trigger('click');await flushPromises();expect(w.get('[data-testid="run-result"]').text()).toContain('while hidden');expect((w.get('[data-testid="task-input-query"]').element as HTMLTextAreaElement).value).toContain('keep');expect(api.streamTask).toHaveBeenCalledTimes(1);expect(api.getWorkflow).toHaveBeenCalledTimes(2)
})
it('shows input source and actual task version differences without rewriting inputs',async()=>{
 const w=await render();await start(w);expect(w.get('[data-testid="task-version-mismatch"]').text()).toContain('7');expect(w.get('[data-testid="task-version-mismatch"]').text()).toContain('8');expect((w.get('[data-testid="task-input-query"]').element as HTMLTextAreaElement).value).toContain('keep')
})
it('cleans delivery on workflow identity changes and rejects late old frames',async()=>{
 const w=await render();await start(w);const signal=api.streamTask.mock.calls[0][3] as AbortSignal;const old=receive
 useRoute().params.workflowId='next';await flushPromises();expect(signal.aborted).toBe(true);old({type:'task_result',seq:1,task_id:'task',run_id:'root',workflow_version:8,outputs:{answer:'old'}})
 await w.get('[data-testid="open-task"]').trigger('click');await flushPromises();expect(w.get('[data-testid="task-run-view"]').text()).not.toContain('old');expect((w.get('[data-testid="task-input-query"]').element as HTMLTextAreaElement).value).toBe('')
})
it('blocks both Task button and external command for unsaved editor changes',async()=>{
 const w=await render();w.getComponent(Canvas).vm.$emit('select-node','fetch');await flushPromises();await w.get('[data-testid="node-name"]').setValue('dirty');await flushPromises();expect(w.get('[data-testid="open-task"]').attributes('disabled')).toBeDefined();w.getComponent(Actions).vm.openExecute();await flushPromises();expect(w.findComponent(Execute).exists()).toBe(false);expect(api.streamTask).not.toHaveBeenCalled();expect(api.saveWorkflow).not.toHaveBeenCalled()
})
it('allows viewing and stopping an existing hidden task after a real unsaved edit',async()=>{
 const w=await render();await start(w);const signal=api.streamTask.mock.calls[0][3] as AbortSignal;w.getComponent(Workspace).vm.$emit('update:rightOpen',false);await flushPromises();w.getComponent(Canvas).vm.$emit('select-node','fetch');await flushPromises();await w.get('[data-testid="node-name"]').setValue('dirty');await flushPromises();expect(w.get('[data-testid="open-task"]').attributes('disabled')).toBeUndefined();w.getComponent(Actions).vm.openExecute();await flushPromises();expect(w.get('[data-testid="run-task"]').attributes('disabled')).toBeDefined();await w.get('[data-testid="task-stop-delivery"]').trigger('click');expect(signal.aborted).toBe(true);expect(api.streamTask).toHaveBeenCalledTimes(1);expect(api.saveWorkflow).not.toHaveBeenCalled()
})


it('keeps pending edge owner and task receipt when a run switch is cancelled',async()=>{
 const w=await render();await start(w);const signal=api.streamTask.mock.calls[0][3] as AbortSignal;w.getComponent(Canvas).vm.$emit('select-edge','v2-edge-0');await flushPromises();await w.get('[data-testid="edge-label"]').setValue('pending');w.getComponent(Actions).vm.openExecute();await flushPromises();expect(w.find('[data-testid="inspector-draft-decision"]').exists()).toBe(true);await w.get('[data-testid="inspector-continue"]').trigger('click');await flushPromises();expect((w.get('[data-testid="edge-label"]').element as HTMLInputElement).value).toBe('pending');expect(signal.aborted).toBe(false);expect(api.saveWorkflow).not.toHaveBeenCalled();expect(api.streamTask).toHaveBeenCalledTimes(1)
})
it('offers both loop invocations without selecting the last node_key and never maps an edited node',async()=>{
 api.streamTask.mockImplementationOnce(async (_id,_inputs,cb)=>{receive=cb;cb({type:'task_init',seq:0,task_id:'task',run_id:'root',workflow_version:7});return new Promise(()=>{})});const w=await render();await start(w);for(const [index,status] of ['success','failed'].entries())receive({type:'node_finished',seq:index+1,task_id:'task',run_id:'root',execution_id:`exec-${index}`,node_key:'fetch',node_type:'future_plugin',iteration_index:index,attempt:index+1,status:status as 'success'|'failed',outputs:{value:index}});await flushPromises();expect(w.getComponent(Canvas).props('executions')).toHaveLength(2);w.getComponent(Canvas).vm.$emit('select-execution','fetch');await flushPromises();const options=w.findAll('[data-testid="run-select-instance"]');expect(options).toHaveLength(2);expect(options.map(b=>b.attributes('aria-pressed'))).toEqual(['false','false']);await options[0]!.trigger('click');expect(w.get('[data-testid="run-selected-identity"]').text()).toContain('exec-0');await options[1]!.trigger('click');expect(w.get('[data-testid="run-selected-identity"]').text()).toContain('exec-1');w.getComponent(Canvas).vm.$emit('select-node','fetch');await flushPromises();await w.get('[data-testid="node-name"]').setValue('different identity content');await flushPromises();expect(w.getComponent(Canvas).props('executions')).toHaveLength(0);expect(api.saveWorkflow).not.toHaveBeenCalled();expect(api.streamTask).toHaveBeenCalledTimes(1)
})
