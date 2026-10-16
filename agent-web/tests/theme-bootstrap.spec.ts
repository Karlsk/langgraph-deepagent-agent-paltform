// @vitest-environment happy-dom
import { Window } from 'happy-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
const app = vi.hoisted(() => ({ use: vi.fn(), mount: vi.fn() }))
vi.mock('vue', async original => ({ ...await original<typeof import('vue')>(), createApp: () => app }))
vi.mock('element-plus', () => ({ default: {} }))
vi.mock('@/App.vue', () => ({ default: {} }))
vi.mock('@/router', () => ({ default: {} }))
beforeEach(() => { vi.stubGlobal('localStorage', new Window({ url: 'http://localhost' }).localStorage) })
afterEach(async () => {
  const { installTheme } = await import('@/composables/useTheme')
  installTheme()()
  localStorage.clear(); vi.restoreAllMocks(); vi.unstubAllGlobals()
  document.documentElement.removeAttribute('data-theme')
})
it.each(['/login', '/register', '/workflow/demo/design'])('sets the saved theme before mount even on %s', async path => {
  vi.resetModules(); app.mount.mockReset()
  window.history.replaceState({}, '', path)
  localStorage.setItem('agent-web.theme', 'dark')
  app.mount.mockImplementation(() => expect(document.documentElement.dataset.theme).toBe('dark'))
  await import('@/main')
  expect(app.mount).toHaveBeenCalledExactlyOnceWith('#app')
})
