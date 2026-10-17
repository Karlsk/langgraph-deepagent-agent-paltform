// @vitest-environment happy-dom
import { expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import SubAgentResourceCard from '@/views/agent/SubAgentResourceCard.vue'
import { subagentRow } from '../fixtures/resource-cards'
import { resourceCardStubs } from '../helpers/resourceCardStubs'
it.each([null,[]])('shows the actual binding semantics for %j without exposing the system prompt',async skills=>{
 const w=mount(SubAgentResourceCard,{props:{agent:subagentRow({skill_names:skills})},global:{stubs:resourceCardStubs}})
 expect(w.text()).toContain('子代理');expect(w.text()).toContain('v2');expect(w.text()).toContain('Role description');expect(w.text()).not.toContain('SECRET_PROMPT');expect(w.text()).toContain(skills===null?'技能：继承':'0 技能')
 for(const [text,event] of [['测试','test'],['历史','history'],['删除','remove']] as const){await w.findAll('button').find(b=>b.text()===text)!.trigger('click');expect(w.emitted(event)).toHaveLength(1)}
 expect(w.emitted('edit')).toBeUndefined();w.unmount()
})
