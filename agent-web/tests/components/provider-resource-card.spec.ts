// @vitest-environment happy-dom
import { expect,it } from 'vitest'
import { mount } from '@vue/test-utils'
import ProviderResourceCard from '@/views/provider/ProviderResourceCard.vue'
import { resourceCardStubs } from '../helpers/resourceCardStubs'
import { providerFixture } from '../fixtures/provider-surfaces'
it('keeps enabled, unknown health, zero count and masked credential distinct',async()=>{
 const row=providerFixture();const w=mount(ProviderResourceCard,{props:{row},global:{stubs:{...resourceCardStubs, ElIcon:true,ElTag:{template:"<span><slot /></span>"}}}})
 expect(w.text()).toContain('已启用模型：0');expect(w.text()).toContain('未探测');expect(w.text()).toContain('启用');expect(w.text()).toContain('****1234')
 await w.get('button[aria-label="模型管理：provider-1"]').trigger('click');expect(w.emitted('models')).toHaveLength(1);expect(w.emitted('edit')).toBeUndefined()
 await w.findAll('button').find(b=>b.text()==='编辑')!.trigger('click');expect(w.emitted('edit')).toHaveLength(1);expect(w.emitted('models')).toHaveLength(1)
 await w.setProps({row:{...row,model_count:undefined as unknown as number,provider:{...row.provider,enabled:false}}})
 expect(w.text()).toContain('已启用模型：未知');expect(w.text()).toContain('禁用');expect(w.findAll('button').find(b=>b.text()==='测试连接')!.attributes('disabled')).toBeDefined()
 w.unmount()
})
