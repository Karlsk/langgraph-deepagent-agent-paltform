// @vitest-environment happy-dom
import { afterEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import SkillGenerateDialog from '@/views/skill/SkillGenerateDialog.vue'
import { resourceDialogStubs } from '../helpers/resourceDialogStubs'
const api=vi.hoisted(()=>({generateSkill:vi.fn()}))
vi.mock('@/api/assets',()=>api)
afterEach(()=>vi.resetAllMocks())
function setup(){return mount(SkillGenerateDialog,{props:{modelValue:true,description:'description a'},global:{stubs:resourceDialogStubs}})}
function submit(w:ReturnType<typeof setup>){return w.findAll('button').find(b=>b.text()==='生成草稿')!.trigger('click')}
it('keeps the original trimmed request and generated draft event',async()=>{
 api.generateSkill.mockResolvedValue({draft:'DRAFT'});const w=setup();await submit(w);await flushPromises();expect(api.generateSkill).toHaveBeenCalledWith({description:'description a',hint:''});expect(w.emitted('generated')).toEqual([['DRAFT']]);w.unmount()
})
it.each(['success','error'])('rejects late %s after target change without unlocking the new generation',async mode=>{
 let old!:(v:unknown)=>void;let fail!:(v:unknown)=>void;let current!:(v:unknown)=>void
 api.generateSkill.mockImplementationOnce(()=>new Promise((r,j)=>{old=r;fail=j})).mockImplementationOnce(()=>new Promise(r=>current=r))
 const w=setup();await submit(w);await flushPromises();await w.setProps({description:'description b'});await submit(w);await flushPromises()
 if(mode==='success')old({draft:'OLD'});else fail(new Error('old error'));await flushPromises();expect(w.emitted('generated')).toBeUndefined();expect(w.findAll('button').find(b=>b.text()==='生成草稿')!.attributes('data-loading')).toBe('true')
 current({draft:'NEW'});await flushPromises();expect(w.emitted('generated')).toEqual([['NEW']]);w.unmount()
})
it.each(['cancel','unmount'])('does not emit a generated draft after %s',async action=>{
 let finish!:(v:unknown)=>void;api.generateSkill.mockImplementation(()=>new Promise(r=>finish=r));const w=setup();await submit(w);await flushPromises()
 if(action==='cancel')await w.findAll('button').find(b=>b.text()==='取消')!.trigger('click');else w.unmount()
 finish({draft:'OLD'});await flushPromises();expect(w.emitted('generated')).toBeUndefined();if(action==='cancel')w.unmount()
})
