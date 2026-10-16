import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, it } from 'vitest'

const css = readFileSync(fileURLToPath(new URL('../src/styles/index.css', import.meta.url)), 'utf8')
function palette(mode: string): Record<string, string> {
  const light = css.match(/:root\s*\{([^}]+)\}/)?.[1] ?? ''
  const dark = css.match(/:root\[data-theme="dark"\]\s*\{([^}]+)\}/)?.[1] ?? ''
  expect(mode === 'dark' ? dark : light).not.toBe('')
  return Object.fromEntries([...`${light}\n${mode === 'dark' ? dark : ''}`.matchAll(/(--color-[\w-]+):\s*(#[\da-f]{6})\s*;/gi)].map(m => [m[1]!, m[2]!]))
}
function luminance(color: string): number {
  const linear = [1, 3, 5].map(offset => parseInt(color.slice(offset, offset + 2), 16) / 255)
    .map(v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
  return linear[0]! * 0.2126 + linear[1]! * 0.7152 + linear[2]! * 0.0722
}
function contrast(a: string, b: string): number {
  const [low, high] = [luminance(a), luminance(b)].sort((x, y) => x - y)
  return (high! + 0.05) / (low! + 0.05)
}
it.each(['light', 'dark'])('%s text and functional boundaries have sufficient contrast on each surface', mode => {
  const colors = palette(mode)
  const color = (name: string) => {
    const value = colors[`--color-${name}`]
    expect(value, `missing ${mode} ${name}`).toBeDefined()
    return value!
  }
  for (const surface of ['bg-canvas', 'bg-surface', 'bg-raised', 'bg-subtle']) {
    for (const text of ['text-primary', 'text-secondary', 'text-tertiary', 'primary-500', 'success-600', 'warning-600', 'danger-600']) {
      expect(contrast(color(text), color(surface)), `${mode} ${text}/${surface}`).toBeGreaterThanOrEqual(4.5)
    }
    for (const edge of ['border-control', 'focus-ring']) expect(contrast(color(edge), color(surface)), `${mode} ${edge}/${surface}`).toBeGreaterThanOrEqual(3)
  }
  for (const solid of ['primary-500', 'primary-600', 'danger-600']) expect(contrast(color('text-on-solid'), color(solid)), `${mode} solid ${solid}`).toBeGreaterThanOrEqual(4.5)
  for (const semantic of ['primary', 'success', 'warning', 'danger']) {
    expect(contrast(color(`${semantic}-${semantic === 'primary' ? '500' : '600'}`), color(`${semantic}-50`)), `${mode} ${semantic} badge`).toBeGreaterThanOrEqual(4.5)
  }
})
it('all global color references have a definition and primary buttons use a solid theme surface', () => {
  const defined = new Set([...css.matchAll(/(--color-[\w-]+)\s*:/g)].map(m => m[1]))
  for (const m of css.matchAll(/var\((--color-[\w-]+)/g)) expect(defined.has(m[1]), m[1]).toBe(true)
  expect(css).not.toContain('linear-gradient(')
  expect(css).toContain('color-scheme: dark')
  expect(css).toContain('--el-bg-color-overlay: var(--color-bg-raised)')
  expect(css).toContain('--el-border-color: var(--color-border-control)')
})
