// @vitest-environment happy-dom
import { effectScope } from 'vue'
import { afterEach,beforeEach,expect,it,vi } from 'vitest'
import { flushPromises,mount,type VueWrapper } from '@vue/test-utils'
import TaskRunPanel from '@/views/workflow/panel/TaskRunPanel.vue'
import { useWorkflowTaskRun } from '@/composables/useWorkflowTaskRun'
import { useWorkflowRunAudit } from '@/composables/useWorkflowRunAudit'
import { richWorkflow } from '../fixtures/workflow-v2'
import type { WorkflowRunDetail, WorkflowRunTreeRow } from '@/api/workflow'
const api=vi.hoisted(()=>({getWorkflow:vi.fn(),streamTask:vi.fn(),fetchTaskStreamUpdates:vi.fn(),getWorkflowRunTree:vi.fn(),getWorkflowRun:vi.fn()}));vi.mock('@/api/workflow',()=>api);vi.mock('@/utils/authStorage',()=>({getUser:()=>({id:5})}))
const scopes:ReturnType<typeof effectScope>[]=[];const wrappers:VueWrapper[]=[]
beforeEach(()=>{vi.clearAllMocks();sessionStorage.clear();api.getWorkflow.mockResolvedValue(richWorkflow)});afterEach(()=>{wrappers.splice(0).forEach(w=>w.unmount());scopes.splice(0).forEach(s=>s.stop())})
async function setup(){const scope=effectScope();scopes.push(scope);const state=scope.run(()=>{const controller=useWorkflowTaskRun({workflowId:()=> 'rich'}),audit=useWorkflowRunAudit(()=> 'rich',()=>controller.rootRunId.value);return {controller,audit}})!;await state.controller.open();const w=mount(TaskRunPanel,{props:{...state,blocked:false,currentDefinition:{...richWorkflow,version:9}}});wrappers.push(w);return {w,...state}}
it('preserves the same controller input across three tabs and keeps versions separate',async()=>{const {w,controller}=await setup();await w.get('[data-testid="task-input-query"]').setValue('{"text":"keep"}');controller.workflowVersion.value=8;await flushPromises();for(const tab of ['details','trace','result'])await w.get(`[data-testid="run-tab-${tab}"]`).trigger('click');expect(controller.values.value.query).toContain('keep');expect(w.text()).toContain('当前文档 v9');expect(w.get('[data-testid="task-version-mismatch"]').text()).toContain('v7');expect(w.get('[data-testid="task-version-mismatch"]').text()).toContain('v8');expect(api.getWorkflowRun).not.toHaveBeenCalled();expect(api.streamTask).not.toHaveBeenCalled()})
it('renders received outputs separately from failed delivery, missing tokens and explicit zero',async()=>{const {w,controller,audit}=await setup();controller.rootRunId.value='root';controller.result.value={run_id:'root',workflow_version:8,duration_ms:0,outputs:{zero:0,flag:false,rows:[]},output_json:'{}'};controller.deliveryStatus.value='failed';await flushPromises();expect(w.get('[data-testid="run-result"]').text()).toContain('"zero": 0');expect(w.text()).toContain('交付失败');await w.get('[data-testid="run-tab-details"]').trigger('click');expect(w.text()).toContain('未记录');controller.instances.value=[{id:undefined,run_id:'root',instance_id:'root:e1',execution_id:'e1',node_key:'fetch',node_type:'future_plugin',canvas_key:null,parent_run_id:null,parent_node_key:null,status:'success',iteration_index:0,sub_run_id:null,tokens:{total:0}}];audit.selectInstance({runId:'root',kind:'execution',id:'e1'});await flushPromises();expect(w.get('[data-testid="run-detail-tokens"]').text()).toContain('"total": 0')})
it('does not execute a blocked saved task and never persists view choices',async()=>{const {w,controller}=await setup();await w.setProps({blocked:true});await w.get('[data-testid="run-task"]').trigger('click');expect(api.streamTask).not.toHaveBeenCalled();await w.get('[data-testid="run-tab-trace"]').trigger('click');expect(controller.definition.value).toEqual(richWorkflow);expect(sessionStorage.getItem('workflow-task:rich')).toBeNull()})
it('uses authorized root audit output during recovery while preserving unconfirmed event delivery',async()=>{const {w,controller,audit}=await setup();controller.rootRunId.value='root';audit.detailsByRun.value={root:{run_id:'root',workflow_id:'rich',status:'success',workflow_version:7,duration_ms:0,output_data:{answer:'authorized'},input_data:{},nodes:[],execution_logs:[]} as never};audit.selectedRunId.value='root';controller.recovery.value=true;await flushPromises();expect(w.get('[data-testid="run-result"]').text()).toContain('authorized');expect(w.get('[data-testid="run-result"]').text()).toContain('授权审计');expect(controller.deliveryStatus.value).toBe('pending');expect(w.text()).toContain('交付终态未确认')})
it('never fills missing instance timing from run totals and exposes the exact received failure',async()=>{const {w,controller,audit}=await setup();controller.rootRunId.value='root';controller.result.value={run_id:'root',workflow_version:7,duration_ms:3200,outputs:{},output_json:'{}'};controller.instances.value=[{run_id:'root',instance_id:'root:e',execution_id:'e',node_key:'fetch',node_type:'future_plugin',canvas_key:null,parent_run_id:null,parent_node_key:null,status:'failed',iteration_index:0,sub_run_id:null,error:'sandbox denied at iteration 0'}];audit.selectInstance({runId:'root',kind:'execution',id:'e'});await w.get('[data-testid="run-tab-details"]').trigger('click');expect(w.get('[data-testid="run-details"]').text()).not.toContain('3200');expect(w.get('[data-testid="run-details"]').text()).toContain('sandbox denied at iteration 0');expect(w.get('[data-testid="run-details"]').text()).toContain('未记录')})

function runDetail(runId = 'root', workflowId = 'rich', version = 7): WorkflowRunDetail {
  return { id: 1, run_id: runId, workflow_id: workflowId, workflow_version: version,
    root_run_id: 'root', parent_run_id: runId === 'root' ? null : 'root',
    status: 'success', duration_ms: 3200, node_count: 0, error_message: null,
    created_by: null, created_at: '2026-10-19T01:00:00Z',
    input_data: {}, output_data: { answer: runId }, output_json: '{}', execution_logs: [], nodes: [] }
}
function runTree(version = 7): WorkflowRunTreeRow[] {
  return [
    { run_id: 'root', workflow_id: 'rich', workflow_version: version, parent_run_id: null, parent_node_key: null, status: 'success' },
    { run_id: 'child', workflow_id: 'child-workflow', workflow_version: 42, parent_run_id: 'root', parent_node_key: 'sub', status: 'success' },
  ]
}
function detailField(w: VueWrapper, label: string): string | null | undefined {
  return w.get('[data-testid="run-details"]').findAll('dt').find(dt => dt.text() === label)!
    .element.nextElementSibling?.textContent
}

it.each(['loading', 'failed'])('keeps root output and duration out of a selected child while %s', async state => {
  const { w, controller, audit } = await setup()
  controller.rootRunId.value = 'root'
  controller.result.value = { run_id: 'root', workflow_version: 7, duration_ms: 9876, outputs: { answer: 'ROOT_ONLY' }, output_json: '{}' }
  api.getWorkflowRun.mockResolvedValueOnce(runDetail())
  api.getWorkflowRunTree.mockResolvedValueOnce(runTree())
  await audit.load()
  let finish!: (value: WorkflowRunDetail) => void
  if (state === 'loading') api.getWorkflowRun.mockReturnValueOnce(new Promise<WorkflowRunDetail>(resolve => { finish = resolve }))
  else api.getWorkflowRun.mockRejectedValueOnce(new Error('synthetic child 503'))
  const selection = audit.selectRun('child')
  await w.get('[data-testid="run-tab-details"]').trigger('click')
  await flushPromises()
  const observed = { run: audit.selectedRunId.value, output: detailField(w, '输出'), duration: detailField(w, '耗时 ms') }
  if (state === 'loading') finish(runDetail('child', 'child-workflow'))
  await selection
  expect(observed).toEqual({ run: 'child', output: '未记录', duration: '未记录' })
  if (state === 'failed') expect(audit.error.value).toContain('无法读取运行审计')
  await audit.selectRun('root')
  await flushPromises()
  expect(detailField(w, '输出')).toContain('root')
  expect(detailField(w, '耗时 ms')).toBe('3200')
})

it('uses the authorized root audit version after empty replay and retains it while viewing a child', async () => {
  sessionStorage.setItem('workflow-task:rich', JSON.stringify({ taskId: 'task', workflowId: 'rich', runId: 'root', workflowVersion: 8, ownerId: 5 }))
  api.fetchTaskStreamUpdates.mockResolvedValueOnce({ events: [], status: 'done', run_id: 'root', replay_state: 'incomplete', replay_incomplete: true })
  const { w, controller, audit } = await setup()
  await w.get('[data-testid="task-input-query"]').setValue('{"text":"keep"}')
  expect(controller.workflowVersion.value).toBeNull()
  api.getWorkflowRun.mockResolvedValueOnce(runDetail('root', 'rich', 8))
  api.getWorkflowRunTree.mockResolvedValueOnce(runTree(8))
  await audit.load()
  await flushPromises()
  expect(w.get('[data-testid="task-version-mismatch"]').text()).toContain('实际运行 v8')
  expect(w.get('[data-testid="run-current-version-mismatch"]').text()).toContain('实际运行 v8')
  expect(w.get('[data-testid="run-result"]').text()).toContain('v8')
  api.getWorkflowRun.mockResolvedValueOnce(runDetail('child', 'child-workflow', 42))
  await audit.selectRun('child')
  await flushPromises()
  expect(w.get('[data-testid="task-version-mismatch"]').text()).toContain('实际运行 v8')
  expect(w.get('[data-testid="run-current-version-mismatch"]').text()).toContain('实际运行 v8')
  expect(controller.values.value.query).toBe('{"text":"keep"}')
  expect(controller.deliveryStatus.value).toBe('pending')
  expect(api.streamTask).not.toHaveBeenCalled()
})

it.each(['run', 'workflow'])('rejects an audit version with a different %s identity', async identity => {
  const { w, controller, audit } = await setup()
  controller.rootRunId.value = 'root'
  audit.detailsByRun.value = { root: runDetail(identity === 'run' ? 'other' : 'root', identity === 'workflow' ? 'other' : 'rich', 8) }
  await flushPromises()
  expect(w.find('[data-testid="task-version-mismatch"]').exists()).toBe(false)
  expect(w.find('[data-testid="run-current-version-mismatch"]').exists()).toBe(false)
})
