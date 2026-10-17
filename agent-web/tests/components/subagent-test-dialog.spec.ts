// @vitest-environment happy-dom
import { expect, it, vi, afterEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import SubAgentTestDialog from '@/views/agent/SubAgentTestDialog.vue'
import { resourceDialogStubs } from '../helpers/resourceDialogStubs'
const api=vi.hoisted(()=>({testSubAgent:vi.fn()}));vi.mock('@/api/subagents',()=>api)
const notify=vi.hoisted(()=>({notifySuccess:vi.fn()}));vi.mock('@/utils/notify',()=>notify)
afterEach(()=>vi.resetAllMocks())
const result=(text:string)=>({final_message:text,turns:0,duration_seconds:0.02,model:'fake/model',trace_id:1})
function setup(){return mount(SubAgentTestDialog,{props:{modelValue:true,agentName:'a'},global:{stubs:resourceDialogStubs}})}
async function run(w:ReturnType<typeof setup>){await w.get('textarea').setValue(' test prompt ');await w.findAll('button').find(b=>b.text()==='执行测试')!.trigger('click');await flushPromises()}
it('keeps the trimmed test request, result metrics and trace event',async()=>{
 api.testSubAgent.mockResolvedValue(result('CURRENT'));const w=setup();await run(w);expect(api.testSubAgent).toHaveBeenCalledWith('a',{prompt:'test prompt'});expect(w.text()).toContain('CURRENT');expect(w.text()).toContain('20ms');await w.findAll('button').find(b=>b.text()==='查看执行详情')!.trigger('click');expect(w.emitted('open-trace')).toEqual([[1]]);w.unmount()
})
it.each(['success','error'])('rejects late %s after changing agent without clearing current loading',async mode=>{
 let old!:(v:unknown)=>void;let fail!:(v:unknown)=>void;let current!:(v:unknown)=>void
 api.testSubAgent.mockImplementationOnce(()=>new Promise((r,j)=>{old=r;fail=j})).mockImplementationOnce(()=>new Promise(r=>current=r));const w=setup();await run(w);await w.setProps({agentName:'b'});await run(w)
 if(mode==='success')old(result('STALE'));else fail(new Error('old'));await flushPromises();expect(w.text()).not.toContain('STALE');expect(notify.notifySuccess).not.toHaveBeenCalled();expect(w.findAll('button').find(b=>b.text()==='执行测试')!.attributes('data-loading')).toBe('true')
 current(result('CURRENT'));await flushPromises();expect(w.text()).toContain('CURRENT');expect(notify.notifySuccess).toHaveBeenCalledWith('已测试：b');w.unmount()
})
it.each(['close','unmount'])('does not install a late test after %s',async mode=>{
 let done!:(v:unknown)=>void;api.testSubAgent.mockImplementation(()=>new Promise(r=>done=r));const w=setup();await run(w);if(mode==='close')await w.findAll('button').find(b=>b.text()==='关闭')!.trigger('click');else w.unmount();done(result('STALE'));await flushPromises();expect(notify.notifySuccess).not.toHaveBeenCalled();if(mode==='close'){expect(w.text()).not.toContain('STALE');w.unmount()}
})
