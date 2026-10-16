// @vitest-environment happy-dom
import { afterEach, expect, it, vi } from 'vitest'
import { flushPromises, mount, enableAutoUnmount } from '@vue/test-utils'
import { createMemoryHistory, createRouter, RouterLink } from 'vue-router'
import App from '@/App.vue'
import { layoutComponents } from '../fixtures/layout-components'
vi.mock('@/composables/useAuth', () => ({ bootstrap: vi.fn(), currentUser: () => ({ id: 1, email: 'shell@example.test' }), logout: vi.fn() }))
vi.mock('@/utils/notify', () => ({ notifySuccess: vi.fn() }))
enableAutoUnmount(afterEach)
async function renderAt(path: string) {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:rest(.*)*', component: { template: '<p>Body stays available</p>' } }] })
  await router.push(path)
  const wrapper = mount(App, { global: { plugins: [router], components: layoutComponents, stubs: { 'router-link': RouterLink } } })
  await flushPromises()
  return { wrapper, router }
}
it('makes all eleven management destinations available from the platform header', async () => {
  const { wrapper } = await renderAt('/workflow')
  const nav = wrapper.get('nav[aria-label="平台导航"]')
  expect(nav.findAll('a').map(a => a.attributes('href')).sort()).toEqual([
    '/agent', '/agentapp', '/bundle', '/chat', '/llm', '/llm/trash', '/mcp', '/settings/permission-groups', '/skill', '/subagent', '/workflow',
  ])
  expect(wrapper.find('.app-sidebar').exists()).toBe(false)
  expect(wrapper.findAll('button[aria-label="用户信息"]')).toHaveLength(1)
  expect(wrapper.findAll('button[aria-label^="切换到"]')).toHaveLength(1)
  expect(wrapper.text()).toContain('Body stays available')
})
it('exposes the current destination and a compact menu with every original destination', async () => {
  const { wrapper, router } = await renderAt('/llm/trash')
  expect(wrapper.get('nav[aria-label="平台导航"] a[href="/llm/trash"]').attributes('aria-current')).toBe('page')
  const compact = wrapper.get('[data-testid="platform-compact-menu"]')
  expect(compact.findAll('a')).toHaveLength(11)
  await router.push('/chat/example-session')
  expect(wrapper.get('nav[aria-label="平台导航"] a[href="/chat"]').attributes('aria-current')).toBe('page')
})
it('preserves fullscreen controls through the shared header', async () => {
  const request = vi.fn().mockResolvedValue(undefined)
  const exit = vi.fn().mockResolvedValue(undefined)
  vi.stubGlobal('document', document)
  Object.defineProperty(document.documentElement, 'requestFullscreen', { configurable: true, value: request })
  Object.defineProperty(document, 'exitFullscreen', { configurable: true, value: exit })
  const { wrapper } = await renderAt('/agent')
  await wrapper.get('button[aria-label="全屏"]').trigger('click')
  expect(request).toHaveBeenCalledOnce()
  Object.defineProperty(document, 'fullscreenElement', { configurable: true, value: document.documentElement })
  await wrapper.get('button[aria-label="全屏"]').trigger('click')
  expect(exit).toHaveBeenCalledOnce()
  Object.defineProperty(document, 'fullscreenElement', { configurable: true, value: null })
  vi.unstubAllGlobals()
})

it.each(['ctrlKey', 'metaKey'])('preserves browser %s link navigation without changing this tab', async modifier => {
  const { wrapper, router } = await renderAt('/agent')
  await wrapper.get('nav[aria-label="平台导航"] a[href="/skill"]').trigger('click', { [modifier]: true })
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/agent')
})
it('ordinary menu links navigate once through the existing router', async () => {
  const { wrapper, router } = await renderAt('/agent')
  const push = vi.spyOn(router, 'push')
  await wrapper.get('nav[aria-label="平台导航"] a[href="/skill"]').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/skill')
  expect(push).toHaveBeenCalledOnce()
})
