// @vitest-environment happy-dom
import {beforeEach,it,expect,vi} from 'vitest'
import {defineComponent,h,provide,inject} from 'vue'
import {mount,flushPromises} from '@vue/test-utils'
import ProviderTrashDetailDialog from '@/views/provider/ProviderTrashDetailDialog.vue'
import {providerFixture} from '../fixtures/provider-surfaces'
import {resourceDialogStubs} from '../helpers/resourceDialogStubs'
import type {DeletedProviderRow,DeletedModelConfigRow} from '@/api/provider'
const mocks=vi.hoisted(()=>({get:vi.fn(),del:vi.fn(),post:vi.fn(),patch:vi.fn(),prompt:vi.fn(),message:vi.fn()}))
vi.mock('@/utils/request',()=>mocks)
vi.mock('element-plus',()=>({ElMessageBox:{prompt:mocks.prompt},ElMessage:mocks.message}))
const key=Symbol('rows')
const Table=defineComponent({name:'ElTable',props:{data:{type:Array,default:()=>[]}},setup(p,{slots}){provide(key,p);return()=>h('div',slots.default?.())}})
const Column=defineComponent({props:{prop:String},setup(p,{slots}){const rows=inject<{data:unknown[]}>(key)!;return()=>h('div',rows.data.map(row=>slots.default?slots.default({row}):String((row as Record<string,unknown>)[p.prop??'']??'')))}})
const A:DeletedProviderRow={...providerFixture(1).provider,name:'A',deleted:true}
const B:DeletedProviderRow={...A,id:2,name:'B'}
const model:DeletedModelConfigRow={id:3,provider_name:'A',name:'same-model',model_id:'upstream-id',ref:'A/same-model',context_size:0,enabled:false,extra_params:{},created_by:null,created_at:null,updated_at:null,deleted:true}
function mountDetail(){return mount(ProviderTrashDetailDialog,{props:{modelValue:true,provider:A},global:{stubs:{...resourceDialogStubs,ElTable:Table,ElPagination:true,ElTableColumn:Column,ElTag:{template:'<span><slot /></span>'},ElDivider:{template:'<div><slot /></div>'}},directives:{loading:()=>{}}}})}
function button(w:ReturnType<typeof mountDetail>,s:string){return w.findAll('button').find(b=>b.text()===s)!}
function deferred<T>(){let resolve!:(v:T)=>void;const promise=new Promise<T>(yes=>{resolve=yes});return {promise,resolve}}
beforeEach(()=>{vi.resetAllMocks();mocks.get.mockResolvedValue([model]);mocks.del.mockResolvedValue(null);mocks.prompt.mockResolvedValue({value:'same-model'})})
it('reloads on visible A to B switch and discards late A',async()=>{
 const a=deferred<DeletedModelConfigRow[]>();mocks.get.mockReturnValueOnce(a.promise).mockResolvedValueOnce([{...model,ref:'B/same-model'}]);const w=mountDetail();await w.setProps({provider:B});await flushPromises();expect(mocks.get).toHaveBeenLastCalledWith('/providers/deleted/B/models', {isCurrent:expect.any(Function)});a.resolve([model]);await flushPromises();expect(w.text()).toContain('B/same-model');expect(w.text()).not.toContain('A/same-model');w.unmount()
})
it.each(['switch','close','unmount'])('invalidates a model prompt on %s',async mode=>{
 const answer=deferred<{value:string}>();mocks.prompt.mockReturnValueOnce(answer.promise);const w=mountDetail();await flushPromises();await button(w,'永久删除').trigger('click');if(mode==='switch')await w.setProps({provider:B});if(mode==='close')await button(w,'关闭').trigger('click');if(mode==='unmount')w.unmount();answer.resolve({value:'same-model'});await flushPromises();expect(mocks.del).not.toHaveBeenCalled();if(mode!=='unmount')w.unmount()
})
it('refreshes only this model table after confirmed hard delete with original headers',async()=>{
 const w=mountDetail();await flushPromises();mocks.get.mockResolvedValueOnce([]);await button(w,'永久删除').trigger('click');await flushPromises();expect(mocks.del).toHaveBeenCalledWith('/providers/A/models/same-model',{isCurrent:expect.any(Function),params:{hard:true},headers:{'X-Confirm-Hard-Delete':'true'}});expect(mocks.get).toHaveBeenCalledTimes(2);expect(w.text()).not.toContain('A/same-model');expect(w.emitted('hard-deleted')).toHaveLength(1);expect(w.emitted('update:modelValue')).toBeUndefined();w.unmount()
})
it.each([404,422,500])('preserves rows and avoids success after %i model deletion failure',async status=>{
 mocks.del.mockRejectedValueOnce(new Error(String(status)));const w=mountDetail();await flushPromises();await button(w,'永久删除').trigger('click');await flushPromises();expect(w.text()).toContain('A/same-model');expect(mocks.message).not.toHaveBeenCalled();expect(w.emitted('hard-deleted')).toBeUndefined();w.unmount()
})
it.each(['cancel','wrong'])('does not delete on %s and keeps exact validator',async mode=>{
 if(mode==='cancel')mocks.prompt.mockRejectedValueOnce('cancel');else mocks.prompt.mockResolvedValueOnce({value:'wrong'});const w=mountDetail();await flushPromises();await button(w,'永久删除').trigger('click');await flushPromises();expect(mocks.del).not.toHaveBeenCalled();const validator=mocks.prompt.mock.calls[0]![2].inputValidator;expect(validator('same-model')).toBe(true);expect(validator('other')).toBe('名称不匹配');w.unmount()
})
it('deletes the original provider and closes its own detail on success',async()=>{
 mocks.prompt.mockResolvedValueOnce({value:'A'});const w=mountDetail();await flushPromises();await button(w,'永久删除此提供商').trigger('click');await flushPromises();expect(mocks.del).toHaveBeenCalledWith('/providers/A',{isCurrent:expect.any(Function),params:{hard:true},headers:{'X-Confirm-Hard-Delete':'true'}});expect(w.emitted('update:modelValue')).toEqual([[false]]);w.unmount()
})
it('does not close B when A provider deletion completes late',async()=>{
 const d=deferred<null>();mocks.del.mockReturnValueOnce(d.promise);mocks.prompt.mockResolvedValueOnce({value:'A'});const w=mountDetail();await flushPromises();await button(w,'永久删除此提供商').trigger('click');await flushPromises();await w.setProps({provider:B});d.resolve(null);await flushPromises();expect(w.emitted('update:modelValue')).toBeUndefined();expect(w.emitted('hard-deleted')).toBeUndefined();expect(mocks.message).not.toHaveBeenCalled();w.unmount()
})
