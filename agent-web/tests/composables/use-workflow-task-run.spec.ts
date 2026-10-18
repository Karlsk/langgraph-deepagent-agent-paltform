// @vitest-environment happy-dom
import { effectScope, ref } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { useWorkflowTaskRun } from '@/composables/useWorkflowTaskRun'
import ExecuteDialog from '@/views/workflow/WorkflowExecuteDialog.vue'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import type { StreamEvent } from '@/types'
const api=vi.hoisted(()=>({getWorkflow:vi.fn(),streamTask:vi.fn(),fetchTaskStreamUpdates:vi.fn(),getWorkflowRunTree:vi.fn()}))
vi.mock('@/api/workflow',()=>api)
vi.mock('@/utils/authStorage',()=>({getUser:()=>({id:5})}))
const scopes: ReturnType<typeof effectScope>[]=[]
const frame=(seq:number,type:StreamEvent['type'],extra:Partial<StreamEvent>={}):StreamEvent=>({type,seq,task_id:'task',...extra})
const init=()=>frame(0,'task_init',{run_id:'root',workflow_id:'rich',workflow_version:8})
let receive: (event:StreamEvent)=>void
function setup(blocked=()=>false){const id=ref('rich');const scope=effectScope();scopes.push(scope);const run=scope.run(()=>useWorkflowTaskRun({workflowId:()=>id.value,blocked}))!;return {run,id,scope}}
beforeEach(()=>{vi.clearAllMocks();sessionStorage.clear();api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow));api.streamTask.mockImplementation(async (_id,_inputs,onFrame)=>{receive=onFrame;onFrame(init());return new Promise(()=>{})});api.fetchTaskStreamUpdates.mockResolvedValue({events:[],status:'running',replay_state:'pending'});api.getWorkflowRunTree.mockResolvedValue([])})
afterEach(()=>{scopes.splice(0).forEach(s=>s.stop());vi.useRealTimers()})
it('coalesces initial loads and reopens without replacing input or stream identity',async()=>{
 const {run}=setup();await Promise.all([run.open(),run.open()]);run.values.value.query='{"text":"keep"}';await run.open();expect(api.getWorkflow).toHaveBeenCalledTimes(1)
 void run.execute();await flushPromises();const signal=api.streamTask.mock.calls[0][3] as AbortSignal;await run.open();expect(signal.aborted).toBe(false);expect(run.values.value.query).toContain('keep');expect(api.streamTask).toHaveBeenCalledTimes(1)
})
it('explicit stop preserves business output and ignores late delivery without calling it success',async()=>{
 vi.useFakeTimers();const {run}=setup();await run.open();run.values.value.query='{}';void run.execute();await flushPromises();receive(frame(1,'task_result',{run_id:'root',workflow_version:8,outputs:{answer:0},duration_ms:0}));run.stopDelivery();receive(frame(2,'done',{status:'success'}));await flushPromises()
 expect(run.result.value?.outputs).toEqual({answer:0});expect(run.deliveryStatus.value).toBe('pending');expect(run.loading.value).toBe(false);expect(run.values.value.query).toBe('{}');expect(vi.getTimerCount()).toBe(0)
})
it('late A delivery cannot overwrite a new B to A generation',async()=>{
 const {run,id}=setup();await run.open();run.values.value.query='{}';void run.execute();await flushPromises();const old=receive;id.value='other';await flushPromises();id.value='rich';await flushPromises();await run.open();old(frame(1,'task_result',{run_id:'old',workflow_version:9,outputs:{secret:'old'}}));expect(run.result.value).toBeNull();expect(run.rootRunId.value).toBeNull()
})
it('a view using the external controller can close without aborting its owner',async()=>{
 const {run}=setup();await run.open();run.values.value.query='{}';void run.execute();await flushPromises();const signal=api.streamTask.mock.calls[0][3] as AbortSignal
 const w=mount(ExecuteDialog,{props:{modelValue:true,workflowId:'rich',controller:run},global:{stubs:{ElDialog:{template:'<div><slot /></div>'}}}});await flushPromises();await w.setProps({modelValue:false});w.unmount();expect(signal.aborted).toBe(false);receive(frame(1,'task_result',{run_id:'root',workflow_version:8,outputs:{answer:'hidden'}}));expect(run.result.value?.outputs.answer).toBe('hidden')
})
it('blocks a dirty execution and preserves optional omissions and explicit falsy inputs',async()=>{
 let blocked=true;const doc=cloneWorkflow(richWorkflow);doc.inputs=[{key:'zero',type:'int',required:true,description:''},{key:'false',type:'bool',required:true,description:''},{key:'empty',type:'list',required:true,description:''},{key:'omit',type:'str',required:false,description:''}];api.getWorkflow.mockResolvedValue(doc)
 const {run}=setup(()=>blocked);await run.open();run.values.value={zero:'0',false:'false',empty:'[]',omit:''};await run.execute();expect(api.streamTask).not.toHaveBeenCalled();blocked=false;void run.execute();await flushPromises();expect(api.streamTask.mock.calls[0][1]).toEqual({zero:0,false:false,empty:[]})
})
it('uses one contiguous gap poll and delivers each business result once',async()=>{
 vi.useFakeTimers();const onExecuted=vi.fn();const scope=effectScope();scopes.push(scope);const run=scope.run(()=>useWorkflowTaskRun({workflowId:()=> 'rich',onExecuted}))!;await run.open();run.values.value.query='{}';void run.execute();await flushPromises();receive(frame(2,'done',{status:'failed'}));receive(frame(2,'done',{status:'failed'}));expect(vi.getTimerCount()).toBe(1)
 api.fetchTaskStreamUpdates.mockResolvedValueOnce({events:[frame(1,'task_result',{run_id:'root',workflow_version:8,outputs:{answer:42}})],status:'done',replay_state:'complete'});await vi.advanceTimersByTimeAsync(1000);expect(run.result.value?.outputs.answer).toBe(42);expect(run.deliveryStatus.value).toBe('failed');expect(onExecuted).toHaveBeenCalledTimes(1);expect(vi.getTimerCount()).toBe(0)
})
it('failed recovery keeps an already received business result and its input',async()=>{
 const {run}=setup();await run.open();run.values.value.query='{}';void run.execute();await flushPromises();receive(frame(1,'task_result',{run_id:'root',workflow_version:8,outputs:{answer:42}}));run.stopDelivery();api.fetchTaskStreamUpdates.mockRejectedValueOnce(new Error('expired'));await run.resume()
 expect(run.result.value?.outputs.answer).toBe(42);expect(run.values.value.query).toBe('{}');expect(run.recovery.value).toBe(true)
})
it('replaying the same result on explicit resume does not publish a second execution',async()=>{
 const onExecuted=vi.fn();const scope=effectScope();scopes.push(scope);const run=scope.run(()=>useWorkflowTaskRun({workflowId:()=> 'rich',onExecuted}))!;await run.open();run.values.value.query='{}';void run.execute();await flushPromises();receive(frame(1,'task_result',{run_id:'root',workflow_version:8,outputs:{answer:42}}));run.stopDelivery()
 api.fetchTaskStreamUpdates.mockResolvedValueOnce({events:[init(),frame(1,'task_result',{run_id:'root',workflow_version:8,outputs:{answer:42}}),frame(2,'done',{status:'success'})],status:'done',run_id:'root',replay_state:'complete'});await run.resume()
 expect(run.result.value?.outputs.answer).toBe(42);expect(run.deliveryStatus.value).toBe('success');expect(onExecuted).toHaveBeenCalledTimes(1)
})
it('audit reads opened after stopping still abort when their owner is disposed',async()=>{
 const {run,scope}=setup();await run.open();run.values.value.query='{}';void run.execute();await flushPromises();run.stopDelivery();api.getWorkflowRunTree.mockReturnValueOnce(new Promise(()=>{}));void run.openTree();const signal=api.getWorkflowRunTree.mock.calls[0][2] as AbortSignal;expect(signal).toBeInstanceOf(AbortSignal);scope.stop();expect(signal.aborted).toBe(true)
})
it('keeps actual version evidence on the root run and does not accept another run result',async()=>{
 const {run}=setup();await run.open();run.values.value.query='{}';void run.execute();await flushPromises();receive(frame(1,'task_result',{run_id:'foreign',workflow_version:99,outputs:{answer:'wrong'}}));expect(run.result.value).toBeNull();expect(run.workflowVersion.value).toBe(8)
 receive(frame(2,'task_result',{run_id:'root',workflow_version:9,outputs:{answer:'actual'}}));expect(run.workflowVersion.value).toBe(9)
})
it('reads the actual authorized audit version without rewriting its input source',async()=>{
 const {run}=setup();await run.open();run.values.value.query='{}';void run.execute();await flushPromises();api.getWorkflowRunTree.mockResolvedValueOnce([{run_id:'root',workflow_id:'rich',workflow_version:9,parent_run_id:null,status:'success'}]);await run.openTree();expect(run.workflowVersion.value).toBe(9);expect(run.definition.value?.version).toBe(7);expect(run.values.value.query).toBe('{}')
})
it('explicitly reloads changed input declarations while retaining raw input and existing result',async()=>{
 const {run}=setup();await run.open();run.values.value.query='{"text":"keep"}';void run.execute();await flushPromises();receive(frame(1,'task_result',{run_id:'root',workflow_version:8,outputs:{answer:42}}));receive(frame(2,'done',{status:'success'}))
 const next=cloneWorkflow(richWorkflow);next.version=9;next.inputs.push({key:'new_required',type:'int',required:true,description:''});api.getWorkflow.mockResolvedValueOnce(next);await run.reloadInputs();expect(run.definition.value?.version).toBe(9);expect(run.values.value.query).toContain('keep');expect(run.values.value.new_required).toBe('');expect(run.result.value?.outputs.answer).toBe(42);expect(api.streamTask).toHaveBeenCalledTimes(1)
})
it('restored active delivery remains running and cannot start a duplicate task',async()=>{
 vi.useFakeTimers();sessionStorage.setItem('workflow-task:rich',JSON.stringify({taskId:'task',workflowId:'rich',runId:'root',workflowVersion:8,ownerId:5}));api.fetchTaskStreamUpdates.mockResolvedValueOnce({events:[init()],status:'running',run_id:'root',replay_state:'pending'});const {run}=setup();await run.open();expect(run.loading.value).toBe(true);await run.execute();expect(api.streamTask).not.toHaveBeenCalled();expect(vi.getTimerCount()).toBe(1)
})
