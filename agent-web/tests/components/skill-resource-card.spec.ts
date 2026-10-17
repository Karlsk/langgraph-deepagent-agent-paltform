// @vitest-environment happy-dom
import { expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import SkillResourceCard from '@/views/skill/SkillResourceCard.vue'
import { skillRow } from '../fixtures/resource-cards'
import { resourceCardStubs } from '../helpers/resourceCardStubs'
it('shows skill metadata and keeps all menu commands separate from edit',async()=>{
 const w=mount(SkillResourceCard,{props:{skill:skillRow(),syncing:true},global:{stubs:resourceCardStubs}})
 expect(w.text()).toContain('技能');expect(w.text()).toContain('v2');expect(w.text()).toContain(skillRow().description)
 for(const [text,event] of [['查看正文','content'],['生成正文','generate'],['删除','remove']] as const){await w.findAll('button').find(b=>b.text()===text)!.trigger('click');expect(w.emitted(event)).toHaveLength(1)}
 expect(w.emitted('edit')).toBeUndefined();expect(w.findAll('button').find(b=>b.text().includes('同步'))!.attributes('disabled')).toBeDefined();w.unmount()
})
