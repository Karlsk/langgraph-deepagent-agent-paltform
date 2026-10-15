// Frontend mirror of the str-key subset of INPUT_PARAM_TYPES in
// app/workflow/validation.py (§3.5). The backend registry is the source of
// truth; keep both in sync whenever the registry changes.
const STRING_INPUT_KEYS: Record<string, ReadonlySet<string>> = {
  llm: new Set(['system_prompt', 'user_prompt']),
  react: new Set(['system_prompt', 'user_prompt']),
  http: new Set(['url', 'method']),
}
const STRING_CONFIG_KEYS: Record<string, ReadonlySet<string>> = {
  llm: new Set(['base_url', 'base_url_env', 'api_key_env']),
  react: new Set(['base_url', 'base_url_env', 'api_key_env']),
  python: new Set(['code']),
}

export function isStringField(nodeType: string, section: 'inputs' | 'config', key: string): boolean {
  const table = section === 'inputs' ? STRING_INPUT_KEYS : STRING_CONFIG_KEYS
  return table[nodeType]?.has(key) ?? false
}

export function isRefValue(value: unknown): value is { ref: string[] } {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    && Object.keys(value).length === 1 && Array.isArray((value as { ref?: unknown }).ref)
    && (value as { ref: unknown[] }).ref.every(segment => typeof segment === 'string')
}

export function refPath(value: { ref: unknown[] }): string {
  return value.ref.join('.')
}
