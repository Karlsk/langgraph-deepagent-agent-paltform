// @vitest-environment happy-dom
import {afterEach,beforeEach,it,expect,vi} from 'vitest'
import {defineComponent,h,provide,inject} from 'vue'
import type {InjectionKey} from 'vue'
import {flushPromises,mount} from '@vue/test-utils'
import {AxiosError} from 'axios'
import type {InternalAxiosRequestConfig,AxiosResponse} from 'axios'
import request from '@/utils/request'
import ProviderList from '@/views/provider/ProviderList.vue'
import ProviderModelDialog from '@/views/provider/ProviderModelDialog.vue'
import ProviderTrashDetailDialog from '@/views/provider/ProviderTrashDetailDialog.vue'
import WebAgentFormDialog from '@/components/WebAgentFormDialog.vue'
import ModelDiscoverDialog from '@/views/provider/ModelDiscoverDialog.vue'
import {providerFixture} from '../fixtures/provider-surfaces'
import {resourceDialogStubs} from '../helpers/resourceDialogStubs'
const feedback=vi.hoisted(()=>({message:Object.assign(vi.fn(),{error:vi.fn()}),refresh:vi.fn(),clear:vi.fn(),reset:vi.fn(),replace:vi.fn(),prompt:vi.fn()}))
vi.mock('element-plus',()=>({ElMessage:feedback.message,ElMessageBox:{confirm:vi.fn(),prompt:feedback.prompt}}))
vi.mock('@/utils/authStorage',()=>({getUserToken:()=>null,clearAuth:feedback.clear}))
vi.mock('@/composables/useAuth',()=>({refreshUserToken:feedback.refresh,resetAuthState:feedback.reset}))
vi.mock('vue-router',()=>({useRouter:()=>({push:vi.fn()})}))
vi.mock('@/router',()=>({default:{currentRoute:{value:{name:'llm',fullPath:'/llm'}},replace:feedback.replace}}))
const originalAdapter=request.defaults.adapter
let pending:Array<{config:InternalAxiosRequestConfig;reject:(e:unknown)=>void}>
const remote=[{id:'one',owned_by:null,raw:{}},{id:'two',owned_by:null,raw:{}}]
function response(config:InternalAxiosRequestConfig,data:unknown):AxiosResponse{return {config,status:200,statusText:'OK',headers:{},data:{code:200,message:'OK',data}}}
const Table=defineComponent({name:'ElTable',props:{data:{type:Array,default:()=>[]}},emits:['selection-change'],setup(p,{slots}){return()=>h('div',[JSON.stringify(p.data),slots.default?.()])}})
const rowsKey:InjectionKey<{data:unknown[]}>=Symbol('rows')
const RowsTable=defineComponent({name:'ElTable',props:{data:{type:Array,default:()=>[]}},setup(p,{slots}){provide(rowsKey,p);return()=>h('div',slots.default?.())}})
const RowsColumn=defineComponent({props:{prop:String},setup(p,{slots}){const rows=inject(rowsKey)!;return()=>h('div',rows.data.map(row=>slots.default?slots.default({row}):String((row as Record<string,unknown>)[p.prop??'']??'')))}})
const stubs={...resourceDialogStubs,ElInput:true,ElSelect:true,ElOption:true,ElIcon:true,ElTag:true,ElPagination:true,ElTable:Table,ElTableColumn:true,ElInputNumber:true,ElSwitch:true,ElDivider:true}
beforeEach(()=>{vi.clearAllMocks();pending=[];request.defaults.adapter=async config=>{
 const url=config.url??''
 if(url==='/providers/page')return response(config,{items:[providerFixture()],total:1,page:1,pageSize:10})
 if(url==='/providers/B/discover-models')return response(config,remote)
 if(url.endsWith('/test')||url.endsWith('/discover-models')||url.endsWith('/models'))return new Promise((_yes,reject)=>{pending.push({config,reject})})
 throw new Error(`unexpected ${url}`)
}})
afterEach(()=>{request.defaults.adapter=originalAdapter})
function fail(index:number,status=500){const {config,reject}=pending[index]!;reject(new AxiosError('late original failure','ERR_BAD_RESPONSE',config,undefined,{...response(config,null),status,data:{code:status,message:'late original failure',data:null}}))}
function mountPage(){return mount(ProviderList,{global:{stubs,directives:{loading:()=>{}}}})}
it.each([500,401])('suppresses stale probe %i at the real interceptor before toast or auth replay',async status=>{
 const w=mountPage();await flushPromises();w.getComponent({name:'ProviderResourceCard'}).vm.$emit('test');await flushPromises();expect(pending).toHaveLength(1);w.getComponent({name:'ProviderResourceCard'}).vm.$emit('edit');await flushPromises();fail(0,status);await flushPromises();expect(feedback.message.error).not.toHaveBeenCalled();expect(feedback.refresh).not.toHaveBeenCalled();expect(feedback.clear).not.toHaveBeenCalled();expect(feedback.replace).not.toHaveBeenCalled();w.unmount()
})
it('keeps a current probe HTTP failure visible',async()=>{
 const w=mountPage();await flushPromises();w.getComponent({name:'ProviderResourceCard'}).vm.$emit('test');await flushPromises();fail(0);await flushPromises();expect(feedback.message.error).toHaveBeenCalledWith('late original failure');w.unmount()
})
it('suppresses the old discovery error after B has loaded through the real interceptor',async()=>{
 const w=mount(ModelDiscoverDialog,{props:{modelValue:true,providerName:'A'},global:{stubs,directives:{loading:()=>{}}}});await w.findAll('button').find(b=>b.text()==='拉取上游模型')!.trigger('click');await flushPromises();await w.setProps({providerName:'B'});await w.findAll('button').find(b=>b.text()==='拉取上游模型')!.trigger('click');await flushPromises();fail(0);await flushPromises();expect(feedback.message.error).not.toHaveBeenCalled();expect(w.text()).toContain('one');w.unmount()
})
it('keeps old serial batch writes on A while suppressing each late HTTP error over B',async()=>{
 const w=mount(ModelDiscoverDialog,{props:{modelValue:true,providerName:'B'},global:{stubs,directives:{loading:()=>{}}}})
 await w.findAll('button').find(b=>b.text()==='拉取上游模型')!.trigger('click');await flushPromises();await w.setProps({providerName:'A'});
 request.defaults.adapter=async config=>config.url==='/providers/A/discover-models'?response(config,remote):new Promise((_yes,reject)=>{pending.push({config,reject})})
 await w.findAll('button').find(b=>b.text()==='拉取上游模型')!.trigger('click');await flushPromises();w.getComponent(Table).vm.$emit('selection-change',remote);await flushPromises();await w.findAll('button').find(b=>b.text()==='创建 2 个')!.trigger('click');await flushPromises();expect(pending).toHaveLength(1)
 await w.setProps({providerName:'B'});fail(0);await flushPromises();expect(pending).toHaveLength(2);expect(pending.map(p=>p.config.url)).toEqual(['/providers/A/models','/providers/A/models']);expect(pending.map(p=>JSON.parse(p.config.data))).toEqual([{name:'one',model_id:'one',enabled:true},{name:'two',model_id:'two',enabled:true}]);fail(1);await flushPromises();expect(feedback.message.error).not.toHaveBeenCalled();expect(w.emitted('created')).toBeUndefined();w.unmount()
})
it.each(['models','trash'] as const)('suppresses old %s list errors after the visible target switches',async kind=>{
 request.defaults.adapter=async config=>config.url?.includes('/B/')?response(config,[]):new Promise((_yes,reject)=>{pending.push({config,reject})})
 const w=kind==='models'?mount(ProviderModelDialog,{props:{providerName:'A',modelValue:true},global:{stubs,directives:{loading:()=>{}}}}):mount(ProviderTrashDetailDialog,{props:{provider:{...providerFixture().provider,name:'A',deleted:true},modelValue:true},global:{stubs,directives:{loading:()=>{}}}})
 await flushPromises();expect(pending).toHaveLength(1);await w.setProps(kind==='models'?{providerName:'B'}:{provider:{...providerFixture(2).provider,name:'B',deleted:true}});await flushPromises();fail(0);await flushPromises();expect(feedback.message.error).not.toHaveBeenCalled();w.unmount()
})
it('suppresses the previous paged-read failure after a newer refresh',async()=>{
 let first=true;request.defaults.adapter=async config=>{if(first){first=false;return new Promise((_yes,reject)=>{pending.push({config,reject})})}return response(config,{items:[providerFixture()],total:1,page:1,pageSize:10})}
 const w=mountPage();await flushPromises();await w.findAll('button').find(b=>b.text()==='刷新')!.trigger('click');await flushPromises();fail(0);await flushPromises();expect(feedback.message.error).not.toHaveBeenCalled();expect(w.text()).toContain('provider-1');w.unmount()
})
it('suppresses an old hard-delete 401 without closing B or replaying auth',async()=>{
 feedback.prompt.mockResolvedValueOnce({value:'A'});request.defaults.adapter=async config=>config.method==='delete'?new Promise((_yes,reject)=>{pending.push({config,reject})}):response(config,[])
 const w=mount(ProviderTrashDetailDialog,{props:{provider:{...providerFixture().provider,name:'A',deleted:true},modelValue:true},global:{stubs,directives:{loading:()=>{}}}});await flushPromises();await w.findAll('button').find(b=>b.text()==='永久删除此提供商')!.trigger('click');await flushPromises();expect(pending).toHaveLength(1);expect(pending[0]!.config.params).toEqual({hard:true});expect(pending[0]!.config.headers.get('X-Confirm-Hard-Delete')).toBe('true');await w.setProps({provider:{...providerFixture(2).provider,name:'B',deleted:true}});fail(0,401);await flushPromises();expect(feedback.message.error).not.toHaveBeenCalled();expect(feedback.refresh).not.toHaveBeenCalled();expect(w.emitted('update:modelValue')).toBeUndefined();w.unmount()
})
it('suppresses a closed provider form HTTP failure at the real interceptor',async()=>{
 request.defaults.adapter=async config=>config.method==='post'?new Promise((_yes,reject)=>{pending.push({config,reject})}):response(config,{items:[providerFixture()],total:1,page:1,pageSize:10})
 const w=mountPage();await flushPromises();await w.findAll('button').find(b=>b.text()==='新增提供商')!.trigger('click');await flushPromises();Object.assign(w.getComponent(WebAgentFormDialog).vm.getForm(),{name:'new-provider',type:'OLLAMA',base_url:'https://fake.invalid',api_key:''});await w.findAll('button').find(b=>b.text()==='确定')!.trigger('click');await flushPromises();expect(pending).toHaveLength(1);w.getComponent(WebAgentFormDialog).vm.close();fail(0);await flushPromises();expect(feedback.message.error).not.toHaveBeenCalled();w.unmount()
})
it.each([500,401])('suppresses an older same-detail model refresh %i after a newer read succeeds',async status=>{
 let reads=0
 const deleted:string[]=[]
 const models=[1,2].map(id=>({id,provider_name:'A',name:`model-${id}`,model_id:`upstream-${id}`,ref:`A/model-${id}`,context_size:null,extra_params:{},enabled:false,created_by:null,created_at:null,updated_at:null,deleted:true}))
 feedback.prompt.mockResolvedValueOnce({value:'model-1'}).mockResolvedValueOnce({value:'model-2'})
 request.defaults.adapter=async config=>{
  if(config.method==='delete'){deleted.push(config.url!);return response(config,null)}
  reads++
  if(reads===2)return new Promise((_yes,reject)=>{pending.push({config,reject})})
  return response(config,reads===1?models:[])
 }
 const w=mount(ProviderTrashDetailDialog,{props:{modelValue:true,provider:{...providerFixture().provider,name:'A',deleted:true}},global:{stubs:{...stubs,ElTable:RowsTable,ElTableColumn:RowsColumn},directives:{loading:()=>{}}}})
 try{
  await flushPromises()
  const deletes=()=>w.findAll('button').filter(b=>b.text()==='永久删除')
  await deletes()[0]!.trigger('click');await flushPromises();expect(reads).toBe(2)
  await deletes()[1]!.trigger('click');await flushPromises();expect(reads).toBe(3)
  expect(deleted).toEqual(['/providers/A/models/model-1','/providers/A/models/model-2'])
  expect(w.getComponent(RowsTable).props('data')).toEqual([])
  fail(0,status);await flushPromises()
  expect(feedback.message.error).not.toHaveBeenCalled()
  expect(feedback.refresh).not.toHaveBeenCalled()
  expect(feedback.clear).not.toHaveBeenCalled()
  expect(feedback.reset).not.toHaveBeenCalled()
  expect(feedback.replace).not.toHaveBeenCalled()
  expect(pending[0]!.config.isCurrent?.()).toBe(false)
  expect(w.getComponent(RowsTable).props('data')).toEqual([])
 }finally{w.unmount()}
})
