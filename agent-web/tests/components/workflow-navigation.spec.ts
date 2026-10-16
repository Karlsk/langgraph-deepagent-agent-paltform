// @vitest-environment happy-dom
import { afterEach, expect, it, vi } from 'vitest'
import { defineComponent, nextTick, ref } from 'vue'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter, RouterLink } from 'vue-router'
import WorkflowAppShell from '@/views/workflow/WorkflowAppShell.vue'
import { workflowMedia } from '../fixtures/workflow-media'
enableAutoUnmount(afterEach)
afterEach(() => { vi.unstubAllGlobals(); document.body.innerHTML = '' })
async function render(wide = false) {
  const media = workflowMedia(wide)
  const router = createRouter({history:createMemoryHistory(),routes:[{path:'/workflow',name:'workflow',component:{template:'<p />'}},...['design','api','logs','monitoring'].map(key=>({path:'/workflow/:workflowId/'+key,name:'workflow-'+key,component:{template:'<p />'}}))]})
  await router.push('/workflow/A/design')
  const root = defineComponent({components:{WorkflowAppShell},setup(){return{open:ref(false),trigger:ref<HTMLButtonElement>(),identity:{workflowId:'A',name:'Alpha',kind:'task' as const,status:'draft' as const,version:7}}},template:`<div class="app-shell"><header class="app-header"><button ref="trigger" data-testid="trigger" @click="open=true">导航</button></header><WorkflowAppShell v-model:navigation-open="open" :identity="identity" active="design" :is-new="false" @restore-navigation-focus="trigger?.focus()"><input data-testid="draft" value="retained" /></WorkflowAppShell></div>`})
  const wrapper=mount(root,{attachTo:document.body,global:{plugins:[router],stubs:{'router-link':RouterLink}}})
  await flushPromises()
  return{wrapper,media,router}
}
it('hides narrow navigation from focus until opened and focuses the overlay',async()=>{
 const {wrapper}=await render();expect(wrapper.get('aside').attributes('inert')).toBeDefined();await wrapper.get('[data-testid="trigger"]').trigger('click');await flushPromises();expect(wrapper.get('aside').attributes('role')).toBe('dialog');expect(wrapper.get('aside').attributes('aria-modal')).toBe('true');expect(wrapper.get('main').attributes('inert')).toBeDefined();expect(wrapper.get('.app-header').attributes('inert')).toBeDefined();expect(wrapper.get('aside').element.contains(document.activeElement)).toBe(true)
})
it('wraps Tab and Shift+Tab inside the open overlay',async()=>{
 const {wrapper}=await render();await wrapper.get('[data-testid="trigger"]').trigger('click');await flushPromises();const buttons=wrapper.get('aside').findAll('a,button');const first=buttons[0]!,last=buttons.at(-1)!; (last.element as HTMLElement).focus();await last.trigger('keydown',{key:'Tab'});expect(document.activeElement).toBe(first.element);await first.trigger('keydown',{key:'Tab',shiftKey:true});expect(document.activeElement).toBe(last.element)
})
it.each(['escape','mask','close'])('restores focus and releases background after %s',async(method)=>{
 const {wrapper}=await render();const draft=wrapper.get('[data-testid="draft"]').element;await wrapper.get('[data-testid="trigger"]').trigger('click');await flushPromises();if(method==='escape')await wrapper.get('aside').trigger('keydown',{key:'Escape'});else await wrapper.get('[data-testid="workflow-navigation-'+method+'"]').trigger('click');await flushPromises();expect(document.activeElement).toBe(wrapper.get('[data-testid="trigger"]').element);expect(wrapper.get('main').attributes('inert')).toBeUndefined();expect(wrapper.get('.app-header').attributes('inert')).toBeUndefined();expect(wrapper.get('[data-testid="draft"]').element).toBe(draft)
})
it('releases modal state at desktop breakpoint and restores narrow trigger only when visible',async()=>{
 const {wrapper,media}=await render();await wrapper.get('[data-testid="trigger"]').trigger('click');await flushPromises();media.resize(true);await flushPromises();expect(wrapper.get('aside').attributes('aria-modal')).toBeUndefined();expect(wrapper.get('main').attributes('inert')).toBeUndefined();expect(wrapper.get('aside').element.contains(document.activeElement)).toBe(true);media.resize(false);await flushPromises();expect(wrapper.get('aside').attributes('inert')).toBeDefined();expect(document.activeElement).toBe(wrapper.get('[data-testid="trigger"]').element)
})
it('keeps desktop sidebar accessible, and removes media listeners on unmount',async()=>{
 const {wrapper,media}=await render(true);expect(wrapper.get('aside').attributes('inert')).toBeUndefined();expect(wrapper.find('[data-testid="workflow-navigation-mask"]').exists()).toBe(false);expect(media.listeners.size).toBe(1);wrapper.unmount();await nextTick();expect(media.listeners.size).toBe(0)
})
it('lets a foreground confirmation dialog receive focus and Escape',async()=>{
 const {wrapper}=await render();await wrapper.get('[data-testid="trigger"]').trigger('click');await flushPromises();const dialog=document.createElement('div');dialog.setAttribute('aria-modal','true');dialog.setAttribute('role','dialog');const cancel=document.createElement('button');dialog.append(cancel);document.body.append(dialog);cancel.focus();expect(document.activeElement).toBe(cancel);cancel.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));await flushPromises();expect(wrapper.get('aside').attributes('aria-modal')).toBe('true');dialog.remove()
})
it('moves focus out of the trigger when it becomes hidden on desktop',async()=>{
 const {wrapper,media}=await render();const trigger=wrapper.get('[data-testid="trigger"]');trigger.element.setAttribute('aria-controls','workflow-application-navigation');(trigger.element as HTMLElement).focus();media.resize(true);await flushPromises();expect(wrapper.get('aside').element.contains(document.activeElement)).toBe(true)
})
it('restores the narrow trigger when CSS hides and blurs the focused desktop sidebar before media dispatch',async()=>{
 const {wrapper,media}=await render(true);const link=wrapper.get('[data-testid="shell-nav-design"]').element as HTMLElement;link.focus();link.blur();media.resize(false);await flushPromises();expect(document.activeElement).toBe(wrapper.get('[data-testid="trigger"]').element)
})
