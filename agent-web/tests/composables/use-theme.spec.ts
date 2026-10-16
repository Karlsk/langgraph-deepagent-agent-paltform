// @vitest-environment happy-dom
import { Window } from 'happy-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

let release: (() => void) | undefined
let dark = false
let media: MediaQueryList
function system(value: boolean): void {
  dark = value
  media.dispatchEvent(new Event('change'))
}
function storage(value: string | null, key: string | null = 'agent-web.theme', area: Storage = localStorage): void {
  window.dispatchEvent(new StorageEvent('storage', { key, newValue: value, storageArea: area }))
}
beforeEach(() => {
  vi.stubGlobal('localStorage', new Window({ url: 'http://localhost' }).localStorage)
  vi.resetModules()
  localStorage.clear()
  document.documentElement.removeAttribute('data-theme')
  dark = false
  media = Object.assign(new EventTarget(), { get matches() { return dark }, media: '(prefers-color-scheme: dark)' }) as MediaQueryList
  // Object.assign evaluates getters; keep a live system preference instead.
  Object.defineProperty(media, 'matches', { get: () => dark })
  vi.stubGlobal('matchMedia', vi.fn(() => media))
})
afterEach(() => {
  release?.(); release = undefined
  vi.restoreAllMocks(); localStorage.clear(); vi.unstubAllGlobals()
  document.documentElement.removeAttribute('data-theme')
})
it('does not read storage or change the DOM merely by importing the module', async () => {
  const read = vi.spyOn(localStorage, 'getItem')
  await import('@/composables/useTheme')
  expect(read).not.toHaveBeenCalled()
  expect(document.documentElement.dataset.theme).toBeUndefined()
})
it.each([false, true])('installs the current system preference before any component exists: dark=%s', async value => {
  dark = value
  const { installTheme, useTheme } = await import('@/composables/useTheme')
  release = installTheme()
  expect(useTheme().theme.value).toBe(value ? 'dark' : 'light')
  expect(document.documentElement.dataset.theme).toBe(value ? 'dark' : 'light')
  expect(localStorage.getItem('agent-web.theme')).toBeNull()
})
it('follows system changes until the user chooses, then writes only the theme enum', async () => {
  const { installTheme, useTheme } = await import('@/composables/useTheme')
  release = installTheme()
  system(true)
  expect(useTheme().theme.value).toBe('dark')
  const writes = vi.spyOn(localStorage, 'setItem')
  useTheme().toggleTheme()
  system(true)
  expect(useTheme().isDark.value).toBe(false)
  expect(writes.mock.calls).toEqual([['agent-web.theme', 'light']])
})
it.each(['dark', 'light'])('restores the explicit preference %s independently of the system', async value => {
  localStorage.setItem('agent-web.theme', value)
  dark = value === 'light'
  const { installTheme, useTheme } = await import('@/composables/useTheme')
  release = installTheme()
  system(!dark)
  expect(useTheme().theme.value).toBe(value)
})
it.each(['auto', '', 'null', '"dark"'])('ignores invalid stored preference %s', async value => {
  localStorage.setItem('agent-web.theme', value)
  dark = true
  const { installTheme, useTheme } = await import('@/composables/useTheme')
  release = installTheme()
  expect(useTheme().theme.value).toBe('dark')
  system(false)
  expect(useTheme().theme.value).toBe('light')
})
it.each(['getter', 'read', 'write'])('survives a storage %s failure and keeps the manual choice in memory', async kind => {
  if (kind === 'getter') {
    const value = localStorage
    Object.defineProperty(window, 'localStorage', { configurable: true, get: () => value })
    vi.spyOn(window, 'localStorage', 'get').mockImplementation(() => { throw new Error('denied') })
  }
  if (kind === 'read') vi.spyOn(localStorage, 'getItem').mockImplementation(() => { throw new Error('denied') })
  if (kind === 'write') vi.spyOn(localStorage, 'setItem').mockImplementation(() => { throw new Error('quota') })
  const { installTheme, useTheme } = await import('@/composables/useTheme')
  expect(() => { release = installTheme(); useTheme().toggleTheme() }).not.toThrow()
  system(false)
  expect(useTheme().theme.value).toBe('dark')
})
it('accepts another tab choice without echoing a storage write', async () => {
  const { installTheme, useTheme } = await import('@/composables/useTheme')
  release = installTheme()
  const writes = vi.spyOn(localStorage, 'setItem')
  storage('dark')
  expect(useTheme().isDark.value).toBe(true)
  system(false)
  expect(useTheme().isDark.value).toBe(true)
  expect(writes).not.toHaveBeenCalled()
})
it.each([null, 'clear'])('returns to the current system strategy after preference removal: %s', async action => {
  localStorage.setItem('agent-web.theme', 'light')
  dark = true
  const { installTheme, useTheme } = await import('@/composables/useTheme')
  release = installTheme()
  storage(null, action === 'clear' ? null : 'agent-web.theme')
  expect(useTheme().isDark.value).toBe(true)
  system(false)
  expect(useTheme().isDark.value).toBe(false)
})
it('ignores other keys, invalid event values, sessionStorage and missing storage areas', async () => {
  const { installTheme, useTheme } = await import('@/composables/useTheme')
  release = installTheme()
  storage('dark', 'auth.userToken')
  storage('auto')
  storage('dark', 'agent-web.theme', sessionStorage)
  window.dispatchEvent(new StorageEvent('storage', { key: 'agent-web.theme', newValue: 'dark' }))
  expect(useTheme().isDark.value).toBe(false)
  system(true)
  expect(useTheme().isDark.value).toBe(true)
})
it('installs once, cleans up idempotently, and can reinstall against fresh storage', async () => {
  const add = vi.spyOn(media, 'addEventListener')
  const remove = vi.spyOn(media, 'removeEventListener')
  const { installTheme, useTheme } = await import('@/composables/useTheme')
  const first = installTheme()
  const second = installTheme()
  expect(add).toHaveBeenCalledTimes(1)
  first(); second()
  expect(remove).toHaveBeenCalledTimes(1)
  system(true); storage('dark')
  expect(useTheme().isDark.value).toBe(false)
  localStorage.setItem('agent-web.theme', 'dark')
  release = installTheme()
  expect(useTheme().isDark.value).toBe(true)
  expect(add).toHaveBeenCalledTimes(2)
})
it('falls back to light when matchMedia is unavailable', async () => {
  vi.stubGlobal('matchMedia', undefined)
  const { installTheme, useTheme } = await import('@/composables/useTheme')
  release = installTheme()
  expect(useTheme().isDark.value).toBe(false)
  useTheme().toggleTheme()
  expect(useTheme().isDark.value).toBe(true)
})
