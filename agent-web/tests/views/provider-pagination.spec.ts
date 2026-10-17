// @vitest-environment happy-dom
import {afterEach,beforeEach,it,expect,vi} from 'vitest'
import {defineComponent,h} from 'vue'
import {flushPromises,mount} from '@vue/test-utils'
import ProviderList from '@/views/provider/ProviderList.vue'
import type {ProviderRowWithMeta} from '@/api/provider'
import {providerFixture} from '../fixtures/provider-surfaces'
import {resourceCardStubs} from '../helpers/resourceCardStubs'
const http=vi.hoisted(()=>({get:vi.fn(),post:vi.fn(),patch:vi.fn(),del:vi.fn()}))
const feedback=vi.hoisted(()=>({confirm:vi.fn(),message:vi.fn()}))
vi.mock('@/utils/request',()=>http)
vi.mock('element-plus',()=>({ElMessage:feedback.message,ElMessageBox:{confirm:feedback.confirm}}))
vi.mock('vue-router',()=>({useRouter:()=>({push:vi.fn()})}))
const Pager=defineComponent({name:'ElPagination',props:['currentPage','pageSize','total'],emits:['update:current-page','update:page-size'],setup:()=>()=>h('div')})
const Input=defineComponent({props:['modelValue','placeholder'],emits:['update:modelValue'],setup(p,{emit}){return()=>h('input',{placeholder:p.placeholder,value:p.modelValue,onInput:(e:Event)=>emit('update:modelValue',(e.target as HTMLInputElement).value)})}})
const Button=defineComponent({props:['loading','disabled'],emits:['click'],setup(p,{slots,emit}){return()=>h('button',{disabled:p.disabled,onClick:()=>emit('click')},slots.default?.())}})
let data:ProviderRowWithMeta[]
beforeEach(()=>{
 vi.resetAllMocks();vi.useFakeTimers({toFake:['setTimeout','clearTimeout']});data=Array.from({length:21},(_,i)=>providerFixture(i+1));feedback.confirm.mockResolvedValue(undefined)
 http.get.mockImplementation(async(path:string,config:{params:{page:number;pageSize:number;keyword?:string}})=>{
  if(path!=='/providers/page')throw new Error(`unexpected request ${path}`)
  const {page,pageSize,keyword}=config.params;const rows=keyword?data.filter(r=>r.provider.name.includes(keyword)):data;return {items:rows.slice((page-1)*pageSize,page*pageSize),total:rows.length,page,pageSize}
 })
 http.del.mockImplementation(async(path:string)=>{data=data.filter(r=>r.provider.name!==path.split('/').at(-1));return null})
})
afterEach(()=>vi.useRealTimers())
function page(){return mount(ProviderList,{global:{stubs:{...resourceCardStubs,ElPagination:Pager,ElInput:Input,ElButton:Button,ElForm:true,ElFormItem:true,ElSelect:true,ElOption:true,ElTag:{template:'<span><slot /></span>'},ElIcon:true},directives:{loading:()=>{}}}})}
function calls(){return http.get.mock.calls.map(([,config])=>config.params)}
function button(w:ReturnType<typeof page>,label:string){return w.findAll('button').find(b=>b.text()===label)!}
it('normalizes last-page deletion exactly once with the real API projection',async()=>{
 const w=page();await flushPromises();w.getComponent(Pager).vm.$emit('update:current-page',3);await flushPromises();await w.get('[data-testid="provider-card-21"]').findAll('button').find(b=>b.text()==='软删除')!.trigger('click');await flushPromises()
 expect(http.del).toHaveBeenCalledExactlyOnceWith('/providers/provider-21',{isCurrent:expect.any(Function)});expect(calls().map(q=>q.page)).toEqual([1,3,3,2]);expect(w.getComponent(Pager).props('currentPage')).toBe(2);expect(w.findAll('.web-agent-resource-card')).toHaveLength(10);expect(http.post).not.toHaveBeenCalled();w.unmount()
})
it('debounces server keyword and rejects late A without clearing current loading',async()=>{
 const w=page();await flushPromises();w.getComponent(Pager).vm.$emit('update:current-page',2);await flushPromises();let a!:(v:unknown)=>void;let b!:(v:unknown)=>void
 http.get.mockImplementation((_path:string,c:{params:{keyword:string}})=>new Promise(yes=>{if(c.params.keyword==='a')a=yes;else b=yes}))
 const input=w.get('input[placeholder="搜索提供商名称"]');await input.setValue('a');await vi.advanceTimersByTimeAsync(299);expect(calls()).toHaveLength(2);await vi.advanceTimersByTimeAsync(1);await input.setValue('b');await vi.advanceTimersByTimeAsync(300)
 expect(calls().slice(-2)).toEqual([{page:1,pageSize:10,keyword:'a'},{page:1,pageSize:10,keyword:'b'}]);a({items:[{...providerFixture(88),provider:{...providerFixture(88).provider,name:'STALE'}}],total:1,page:1,pageSize:10});await flushPromises();expect(w.get('[aria-label="资源列表"]').attributes('aria-busy')).toBe('true')
 b({items:[providerFixture(99)],total:1,page:1,pageSize:10});await flushPromises();expect(w.text()).toContain('provider-99');expect(w.text()).not.toContain('STALE');w.unmount()
})
it('preserves supported filter and page size through refresh without N+1 reads or automatic probes',async()=>{
 const w=page();await flushPromises();await w.get('input').setValue('provider');await vi.advanceTimersByTimeAsync(300);w.getComponent(Pager).vm.$emit('update:page-size',20);await flushPromises();await button(w,'刷新').trigger('click');await flushPromises();expect(calls().at(-1)).toEqual({page:1,pageSize:20,keyword:'provider'});expect(w.findAll('.web-agent-resource-card')).toHaveLength(20);expect(http.post).not.toHaveBeenCalled();expect(http.get.mock.calls.every(([path])=>path==='/providers/page')).toBe(true);w.unmount()
})
it('separates loading, failed, empty and filtered-empty states and retries',async()=>{
 let reject!:(v:unknown)=>void;http.get.mockReturnValueOnce(new Promise((_yes,no)=>{reject=no}));const w=page();await flushPromises();expect(w.text()).toContain('加载中');reject(new Error('fake 500'));await flushPromises();expect(w.get('[role="alert"]').text()).toContain('加载失败');expect(w.text()).not.toContain('暂无提供商');data=[];await button(w,'重试').trigger('click');await flushPromises();expect(w.text()).toContain('暂无提供商');expect(w.find('[role="alert"]').exists()).toBe(false);await w.get('input').setValue('missing');await vi.advanceTimersByTimeAsync(300);await flushPromises();expect(w.text()).toContain('没有匹配');w.unmount()
})
it('does not invalidate a probe merely because its row leaves the current page',async()=>{
 let resolve!:(v:unknown)=>void;http.post.mockReturnValueOnce(new Promise(yes=>{resolve=yes}));const w=page();await flushPromises();await button(w,'测试连接').trigger('click');w.getComponent(Pager).vm.$emit('update:current-page',2);await flushPromises();resolve({status:'UP',latency_ms:0,error_message:null});await flushPromises();expect(feedback.message).toHaveBeenCalledWith(expect.objectContaining({message:'已探测：正常（0ms）'}));expect(calls().map(q=>q.page)).toEqual([1,2,2]);w.unmount()
})
