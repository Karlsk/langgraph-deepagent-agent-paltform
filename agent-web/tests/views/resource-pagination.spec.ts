// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import McpList from '@/views/mcp/McpList.vue'
import SkillList from '@/views/skill/SkillList.vue'
import SubAgentList from '@/views/agent/SubAgentList.vue'
import {mcpRow, skillRow, subagentRow} from '../fixtures/resource-cards'
import {resourceCardStubs} from '../helpers/resourceCardStubs'
const http = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn(), put: vi.fn(), del: vi.fn() }))
vi.mock('@/utils/request', () => http)
const feedback = vi.hoisted(() => ({ confirm: vi.fn().mockResolvedValue(undefined), message: Object.assign(vi.fn(), { error: vi.fn(), success: vi.fn() }) }))
vi.mock('element-plus', () => ({ ElMessage: feedback.message, ElMessageBox: { confirm: feedback.confirm } }))
const Pager = defineComponent({ name: 'ElPagination', props: ['currentPage', 'pageSize', 'total'], emits: ['current-change', 'size-change'], setup: () => () => h('div') })
const Input = defineComponent({ props: ['modelValue', 'placeholder'], emits: ['update:modelValue'], setup(props, { emit }) { return () => h('input', { placeholder: props.placeholder, value: props.modelValue, onInput: (event: Event) => emit('update:modelValue', (event.target as HTMLInputElement).value) }) } })
const Button = defineComponent({ props: ['loading', 'disabled'], emits: ['click'], setup(props, { slots, emit }) { return () => h('button', { disabled: props.disabled, onClick: () => emit('click') }, slots.default?.()) } })

const cases=[
  {component:McpList,path:'/mcp-servers',prefix:'mcp',row:mcpRow},
  {component:SkillList,path:'/skills',prefix:'skill',row:skillRow},
  {component:SubAgentList,path:'/subagents',prefix:'subagent',row:subagentRow},
] as const
let data: Array<{name:string}>
let endpoint=''
beforeEach(()=>{
 vi.resetAllMocks();feedback.confirm.mockResolvedValue(undefined)
 vi.useFakeTimers({toFake:['setTimeout','clearTimeout']})
 http.get.mockImplementation(async(path:string,config?:{params:{page:number;pageSize:number;keyword?:string}})=>{
   if(path!==endpoint+'/page')return []
   const {page,pageSize,keyword}=config!.params
   const rows=keyword?data.filter(r=>r.name.includes(keyword)):data
   return {items:rows.slice((page-1)*pageSize,page*pageSize),total:rows.length,page,pageSize}
 })
 http.del.mockImplementation(async(path:string)=>{data=data.filter(row=>row.name!==decodeURIComponent(path.split('/').at(-1)!));return null})
})
afterEach(()=>vi.useRealTimers())
function page(c:typeof cases[number]){
 endpoint=c.path;data=Array.from({length:21},(_,i)=>c.row({name:`row-${i+1}`}))
 return mount(c.component,{global:{stubs:{...resourceCardStubs,ElPagination:Pager,ElInput:Input,ElButton:Button,ElForm:true,ElFormItem:true,ElSelect:true,ElOption:true,ElOptionGroup:true,ElIcon:true},directives:{loading:()=>{}}}})
}
function calls(){return http.get.mock.calls.filter(([p])=>p===endpoint+'/page').map(([,config])=>config.params)}
function button(w:ReturnType<typeof page>,label:string){return w.findAll('button').find(b=>b.text()===label)!}
describe.each(cases)('$prefix real page + API projection',c=>{
 it('deletes the only last-page record and performs one bounded normalization read',async()=>{
  const w=page(c);await flushPromises();w.findComponent(Pager).vm.$emit('current-change',3);await flushPromises()
  await w.get(`[data-testid="${c.prefix}-card-row-21"]`).findAll('button').find(b=>b.text()==='删除')!.trigger('click');await flushPromises()
  expect(http.del).toHaveBeenCalledExactlyOnceWith(c.path+'/row-21');expect(calls().map(q=>q.page)).toEqual([1,3,3,2]);expect(w.findComponent(Pager).props('currentPage')).toBe(2);expect(w.findAll(`[data-testid^="${c.prefix}-card-"]`)).toHaveLength(10);w.unmount()
 })
 it('debounces filters and rejects old results without clearing the current loading',async()=>{
  const w=page(c);await flushPromises();w.findComponent(Pager).vm.$emit('current-change',2);await flushPromises()
  let a!:(v:unknown)=>void;let b!:(v:unknown)=>void
  http.get.mockImplementation((path:string,config?:{params:{keyword?:string}})=>path===endpoint+'/page'?new Promise(r=>{if(config?.params.keyword==='a')a=r;else b=r}):Promise.resolve([]))
  const input=w.get('input[placeholder="按名称模糊搜索"]');await input.setValue('a');await vi.advanceTimersByTimeAsync(299);expect(calls()).toHaveLength(2);await vi.advanceTimersByTimeAsync(1);await input.setValue('b');await vi.advanceTimersByTimeAsync(300)
  expect(calls().slice(-2)).toEqual([{page:1,pageSize:10,keyword:'a'},{page:1,pageSize:10,keyword:'b'}])
  a({items:[c.row({name:'STALE'})],total:1,page:1,pageSize:10});await flushPromises();expect(w.get('[aria-label="资源列表"]').attributes('aria-busy')).toBe('true')
  b({items:[c.row({name:'CURRENT'})],total:1,page:1,pageSize:10});await flushPromises();expect(w.text()).toContain('CURRENT');expect(w.text()).not.toContain('STALE');w.unmount()
 })
 it('keeps page size and filters for refresh with only supported wire keys',async()=>{
  const w=page(c);await flushPromises();await w.get('input[placeholder="按名称模糊搜索"]').setValue('row');await vi.advanceTimersByTimeAsync(300);w.findComponent(Pager).vm.$emit('size-change',20);await flushPromises();await button(w,'刷新').trigger('click');await flushPromises();expect(calls().at(-1)).toEqual({page:1,pageSize:20,keyword:'row'});w.unmount()
 })
 it('shows failure/retry, real empty and no-match independently and does no per-card requests',async()=>{
  http.get.mockImplementation(async(path:string)=>{if(path===endpoint+'/page')throw new Error('synthetic 500');return []})
  const w=page(c);await flushPromises();expect(w.get('[role="alert"]').text()).toContain('失败');expect(w.text()).not.toContain('没有匹配')
  http.get.mockImplementation(async(path:string)=>path===endpoint+'/page'?{items:[],total:0,page:1,pageSize:10}:[])
  await button(w,'重试').trigger('click');await flushPromises();expect(w.find('[role="alert"]').exists()).toBe(false);expect(w.text()).toContain('还没有')
  await w.get('input[placeholder="按名称模糊搜索"]').setValue('missing');await vi.advanceTimersByTimeAsync(300);await flushPromises();expect(w.text()).toContain('没有匹配')
  expect(http.get.mock.calls.filter(([path])=>String(path).includes('/content')||String(path).includes('/tools')&&path!=='/tools/catalog')).toHaveLength(0);w.unmount()
 })
 it('cleans pending debounce on unmount',async()=>{
  const w=page(c);await flushPromises();await w.get('input[placeholder="按名称模糊搜索"]').setValue('not-sent');w.unmount();await vi.advanceTimersByTimeAsync(300);expect(calls()).toHaveLength(1)
 })
})
