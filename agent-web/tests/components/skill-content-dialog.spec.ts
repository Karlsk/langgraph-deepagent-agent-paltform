// @vitest-environment happy-dom
import { afterEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import SkillContentDialog from '@/views/skill/SkillContentDialog.vue'
import { resourceDialogStubs } from '../helpers/resourceDialogStubs'
const api=vi.hoisted(()=>({getSkillContent:vi.fn()}))
vi.mock('@/api/assets',()=>api)
afterEach(()=>vi.resetAllMocks())
it('loads a new target and rejects old success/finally while showing current loading',async()=>{
 let a!:(v:unknown)=>void;let b!:(v:unknown)=>void
 api.getSkillContent.mockImplementationOnce(()=>new Promise(r=>a=r)).mockImplementationOnce(()=>new Promise(r=>b=r))
 const w=mount(SkillContentDialog,{props:{modelValue:true,name:'a'},global:{stubs:resourceDialogStubs,directives:{loading:()=>{}}}})
 expect(w.text()).toContain('加载中');await w.setProps({name:'b'});expect(api.getSkillContent).toHaveBeenLastCalledWith('b')
 a({name:'a',content:'STALE'});await flushPromises();expect(w.text()).not.toContain('STALE');expect(w.text()).toContain('加载中')
 b({name:'b',content:'CURRENT'});await flushPromises();expect(w.text()).toContain('CURRENT');w.unmount()
})
it('offers retry for failure rather than claiming empty content',async()=>{
 api.getSkillContent.mockRejectedValueOnce(new Error('failed')).mockResolvedValueOnce({name:'a',content:'RECOVERED'})
 const w=mount(SkillContentDialog,{props:{modelValue:true,name:'a'},global:{stubs:resourceDialogStubs,directives:{loading:()=>{}}}})
 await flushPromises();expect(w.find('[role="alert"]').exists()).toBe(true);expect(w.text()).not.toContain('暂无正文')
 await w.findAll('button').find(b=>b.text()==='重试')!.trigger('click');await flushPromises();expect(w.text()).toContain('RECOVERED');w.unmount()
})
it('does not refill a closed/reopened cycle or unmounted view',async()=>{
 let finish!:(v:unknown)=>void;api.getSkillContent.mockImplementationOnce(()=>new Promise(r=>finish=r)).mockResolvedValue({name:'a',content:'NEW'})
 const w=mount(SkillContentDialog,{props:{modelValue:true,name:'a'},global:{stubs:resourceDialogStubs,directives:{loading:()=>{}}}})
 await w.setProps({modelValue:false});await w.setProps({modelValue:true});await flushPromises();finish({name:'a',content:'OLD'});await flushPromises();expect(w.text()).toContain('NEW');expect(w.text()).not.toContain('OLD');w.unmount()
})
