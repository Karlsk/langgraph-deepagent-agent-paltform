// @vitest-environment happy-dom
import { expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import McpResourceCard from '@/views/mcp/McpResourceCard.vue'
import { mcpRow } from '../fixtures/resource-cards'
import { resourceCardStubs } from '../helpers/resourceCardStubs'
function card(props = {}) { return mount(McpResourceCard,{props:{server:mcpRow(),...props},global:{stubs:resourceCardStubs}}) }
it('shows MCP identity, independent enabled/health and unknown tool count without connection secrets',()=>{
 const wrapper=card();expect(wrapper.text()).toContain('MCP');expect(wrapper.text()).toContain('启用');expect(wrapper.text()).toContain('未探测');expect(wrapper.text()).toContain('工具数未读取');expect(wrapper.text()).not.toContain('SECRET_');wrapper.unmount()
})
it('shows successful zero tools even for a disabled server without inferring health from enabled',()=>{
 const wrapper=card({server:mcpRow({enabled:false}),health:{status:'up',message:'正常',toolCount:0}})
 expect(wrapper.text()).toContain('禁用');expect(wrapper.text()).toContain('正常');expect(wrapper.text()).toContain('0 工具');wrapper.unmount()
})
it('keeps all selected actions separate from the primary edit',async()=>{
 const wrapper=card();await wrapper.get('button[aria-label="编辑：mcp-demo"]').trigger('click');expect(wrapper.emitted('edit')).toHaveLength(1)
 for(const [text,event] of [['查看工具','tools'],['测试连接','test'],['删除','remove']] as const){await wrapper.findAll('button').find(b=>b.text()===text)!.trigger('click');expect(wrapper.emitted(event)).toHaveLength(1)}
 expect(wrapper.emitted('edit')).toHaveLength(1);wrapper.unmount()
})
it('disables only the pending test action',()=>{
 const wrapper=card({testing:true});const buttons=wrapper.findAll('button');expect(buttons.find(b=>b.text().includes('测试连接'))!.attributes('disabled')).toBeDefined();expect(buttons.find(b=>b.text()==='查看工具')!.attributes('disabled')).toBeUndefined();wrapper.unmount()
})
