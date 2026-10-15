import { describe, expect, it } from 'vitest'
import { pythonParameterHints } from '@/workflow/pythonParameterHints'

describe('conservative main parameter hints', () => {
  it.each([
    ['def main(a, b):\n    return {"result": a}', ['a', 'b']],
    ['def main(): return {}', []],
    ['# def main(fake):\ndef main(real): return {"def main(nope):": real}', ['real']],
    ['banner = """def main(fake):\ntext\n"""\ndef main(real): return {}', ['real']],
    ['def helper():\n    def main(nested): return {}\ndef main(real): return {}', ['real']],
  ])('extracts only a confirmed top-level simple definition: %s', (code, expected) => {
    expect(pythonParameterHints(code as string)).toEqual(expected)
  })
  it.each([
    'def main(a=1): return {}', 'def main(a: int): return {}',
    'def main(a, /): return {}', 'def main(*args): return {}', 'def main(**kwargs): return {}',
    'def main(a, *, b): return {}', 'def main(a) -> dict: return {}',
    'def main(\n a,\n b\n): return {}', '@decorator\ndef main(a): return {}',
    'async def main(a): return {}', 'def main(a,a): return {}', 'def main(class): return {}',
    'def main(a): return {}\ndef main(b): return {}',
    'def main(a): return {}\nmain = other', 'main = other\ndef main(a): return {}',
    'if ready:\n    def main(a): return {}', 'banner = "def main(fake):"',
    'def main(a): return {}\nif flag:\n    def main(b): return {}',
    'def main(a): return {}\nif flag:\n    main = other',
    '# def main(fake):', '"""unterminated\ndef main(fake):', 'def main(参数): return {}',
  ])('falls back to manual bindings for an uncertain signature: %s', code => {
    expect(pythonParameterHints(code)).toBeNull()
  })
})
