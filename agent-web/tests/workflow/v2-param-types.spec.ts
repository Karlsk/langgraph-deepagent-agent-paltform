import { describe, expect, it } from 'vitest'
import { isRefValue, isStringField, refPath } from '@/workflow/v2ParamTypes'

describe('v2 param type table mirrors backend INPUT_PARAM_TYPES str keys', () => {
  it('marks registered str input keys per node type', () => {
    expect(isStringField('llm', 'inputs', 'system_prompt')).toBe(true)
    expect(isStringField('llm', 'inputs', 'user_prompt')).toBe(true)
    expect(isStringField('react', 'inputs', 'system_prompt')).toBe(true)
    expect(isStringField('http', 'inputs', 'url')).toBe(true)
    expect(isStringField('http', 'inputs', 'method')).toBe(true)
  })
  it('keeps non-str inputs and unknown types on the JSON protocol', () => {
    expect(isStringField('llm', 'inputs', 'messages')).toBe(false)
    expect(isStringField('react', 'inputs', 'tools')).toBe(false)
    expect(isStringField('http', 'inputs', 'headers')).toBe(false)
    expect(isStringField('python', 'inputs', 'anything')).toBe(false)
    expect(isStringField('loop', 'inputs', 'items')).toBe(false)
  })
  it('marks str config keys and leaves typed config on JSON', () => {
    expect(isStringField('python', 'config', 'code')).toBe(true)
    expect(isStringField('llm', 'config', 'base_url')).toBe(true)
    expect(isStringField('llm', 'config', 'api_key_env')).toBe(true)
    expect(isStringField('llm', 'config', 'temperature')).toBe(false)
    expect(isStringField('http', 'config', 'timeout')).toBe(false)
    expect(isStringField('subworkflow', 'config', 'workflow_id')).toBe(false)
  })
})

describe('ref value helpers', () => {
  it('detects {ref:[...]} leaves', () => {
    expect(isRefValue({ ref: ['sys', 'run_id'] })).toBe(true)
    expect(isRefValue({ ref: [] })).toBe(true)
    expect(isRefValue('text')).toBe(false)
    expect(isRefValue(null)).toBe(false)
    expect(isRefValue(['ref'])).toBe(false)
    expect(isRefValue({ refs: ['a'] })).toBe(false)
  })
  it('renders ref paths dotted', () => {
    expect(refPath({ ref: ['nodes', 'step', 'outputs', 'response'] })).toBe('nodes.step.outputs.response')
  })
})
