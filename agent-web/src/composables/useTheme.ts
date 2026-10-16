/** Theme presentation is independent of authentication, routes and editable documents. */
import { computed, readonly, ref, type ComputedRef, type Ref } from 'vue'

export type ThemeMode = 'light' | 'dark'
const theme = ref<ThemeMode>('light')
const isDark = computed(() => theme.value === 'dark')
const storageKey = 'agent-web.theme'
let fixed = false
let storage: Storage | null = null
let media: MediaQueryList | null = null
let dispose: (() => void) | null = null

function isTheme(value: string | null): value is ThemeMode {
  return value === 'light' || value === 'dark'
}
function systemTheme(): ThemeMode { return media?.matches ? 'dark' : 'light' }
function applyTheme(value: ThemeMode): void {
  theme.value = value
  document.documentElement.dataset.theme = value
}
function toggleTheme(): void {
  fixed = true
  applyTheme(isDark.value ? 'light' : 'dark')
  try { storage?.setItem(storageKey, theme.value) } catch { /* Keep the manual choice for this page. */ }
}

/** Install once before mount; the returned cleanup also supports Vite HMR. */
export function installTheme(): () => void {
  if (dispose) return dispose
  let saved: string | null = null
  try { storage = window.localStorage; saved = storage.getItem(storageKey) } catch { /* Storage can be denied. */ }
  try { media = window.matchMedia?.('(prefers-color-scheme: dark)') ?? null } catch { media = null }
  fixed = isTheme(saved)
  applyTheme(isTheme(saved) ? saved : systemTheme())
  const systemChanged = (): void => { if (!fixed) applyTheme(systemTheme()) }
  const storageChanged = (event: StorageEvent): void => {
    if (!storage || event.storageArea !== storage || (event.key !== null && event.key !== storageKey)) return
    if (event.key === null || event.newValue === null) {
      fixed = false
      applyTheme(systemTheme())
    } else if (isTheme(event.newValue)) {
      fixed = true
      applyTheme(event.newValue)
    }
  }
  media?.addEventListener('change', systemChanged)
  window.addEventListener('storage', storageChanged)
  let active = true
  const cleanup = (): void => {
    if (!active) return
    active = false
    media?.removeEventListener('change', systemChanged)
    window.removeEventListener('storage', storageChanged)
    media = null
    storage = null
    dispose = null
  }
  dispose = cleanup
  return cleanup
}

export function useTheme(): { theme: Readonly<Ref<ThemeMode>>; isDark: ComputedRef<boolean>; toggleTheme: () => void } {
  return { theme: readonly(theme), isDark, toggleTheme }
}
