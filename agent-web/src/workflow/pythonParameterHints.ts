/** Conservative UI hints only. The server's Python AST admission remains authoritative. */
export function pythonParameterHints(code: string): string[] | null {
  let clean = '', index = 0, quote = '', triple = false
  while (index < code.length) {
    const char = code[index]!
    if (quote) {
      if (char === '\\') {
        clean += ' '
        index++
        if (index < code.length) clean += code[index] === '\n' ? '\n' : ' '
        index++
      } else if (triple && code.slice(index, index + 3) === quote.repeat(3)) {
        clean += '   '; index += 3; quote = ''; triple = false
      } else if (!triple && char === quote) {
        clean += ' '; index++; quote = ''
      } else {
        if (!triple && char === '\n') return null
        clean += char === '\n' ? '\n' : ' '; index++
      }
      continue
    }
    if (char === '#') {
      while (index < code.length && code[index] !== '\n') { clean += ' '; index++ }
    } else if (char === '"' || char === "'") {
      quote = char; triple = code.slice(index, index + 3) === char.repeat(3)
      clean += triple ? '   ' : ' '; index += triple ? 3 : 1
    } else { clean += char; index++ }
  }
  if (quote) return null
  const lines = clean.split('\n')
  const functionIndents: number[] = []
  for (const line of lines) {
    if (!line.trim()) continue
    // Tabs and mixed indentation need a real parser; leave those signatures manual.
    if (/^\s*\t/.test(line)) return null
    const indent = line.length - line.trimStart().length
    while (functionIndents.length && indent <= functionIndents.at(-1)!) functionIndents.pop()
    if (indent && !functionIndents.length && /\bmain\b/.test(line)) return null
    if (/^\s*(?:async\s+)?def\s+/.test(line)) functionIndents.push(indent)
  }
  const declarations = lines.flatMap((line, lineIndex) => /^(?:async\s+)?def\s+main\b/.test(line) ? [lineIndex] : [])
  if (declarations.length !== 1) return null
  const lineIndex = declarations[0]!
  // Other top-level uses can redefine/alias/import main; manual binding is safer.
  if (lines.some((line, i) => i !== lineIndex && /^\S/.test(line) && /\bmain\b/.test(line))) return null
  const previous = lines.slice(0, lineIndex).filter(line => line.trim()).at(-1)
  if (previous?.startsWith('@')) return null
  const match = /^def\s+main\s*\(([^()]*)\)\s*:/.exec(lines[lineIndex]!)
  if (!match) return null
  const raw = match[1]!.trim()
  if (!raw) return []
  const params = raw.split(',').map(value => value.trim())
  if (params.at(-1) === '') params.pop()
  const keywords = new Set('False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield match case'.split(' '))
  if (params.some(value => !/^[A-Za-z_][A-Za-z0-9_]*$/.test(value) || keywords.has(value)) || new Set(params).size !== params.length) return null
  return params
}
