import { readdirSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { join } from 'node:path'
import { expect, it } from 'vitest'
const root = fileURLToPath(new URL('../src', import.meta.url))
function components(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap(entry => entry.isDirectory() ? components(join(dir, entry.name)) : entry.name.endsWith('.vue') ? [join(dir, entry.name)] : [])
}
it('uses defined global color tokens without fixed component colors or fallbacks', () => {
  const css = readFileSync(join(root, 'styles/index.css'), 'utf8')
  const definitions = new Set([...css.matchAll(/(--color-[\w-]+)\s*:/g)].map(m => m[1]))
  const violations: string[] = []
  for (const path of components(root)) {
    const source = readFileSync(path, 'utf8')
    for (const m of source.matchAll(/var\((--color-[\w-]+)/g)) if (!definitions.has(m[1])) violations.push(`${path}: undefined ${m[1]}`)
    for (const block of source.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)) {
      if (/#[\da-f]{3,8}\b|rgba?\(|:\s*(white|black)\b/i.test(block[1]!)) violations.push(`${path}: fixed local color`)
    }
  }
  expect(violations).toEqual([])
})
