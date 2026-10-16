import { vi } from 'vitest'

export function workflowMedia(wide = false) {
  let matches = wide
  const listeners = new Set<(event: MediaQueryListEvent) => void>()
  const media = {
    get matches() { return matches },
    media: '(min-width: 1280px)',
    addEventListener: vi.fn((_name: string, listener: (event: MediaQueryListEvent) => void) => listeners.add(listener)),
    removeEventListener: vi.fn((_name: string, listener: (event: MediaQueryListEvent) => void) => listeners.delete(listener)),
  }
  vi.stubGlobal('matchMedia', vi.fn(() => media))
  return {
    media,
    resize(wide: boolean) { matches = wide; listeners.forEach(listener => listener({ matches } as MediaQueryListEvent)) },
    listeners,
  }
}
