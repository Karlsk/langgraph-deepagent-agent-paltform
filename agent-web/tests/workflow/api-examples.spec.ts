import { execFileSync } from 'node:child_process'
import { expect, it } from 'vitest'
import { buildWorkflowApiExamples } from '@/workflow/apiExamples'
import { cloneWorkflow, type FieldDefDTO } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
const field = (key: string, type: FieldDefDTO['type'], fields: FieldDefDTO[] | null = null): FieldDefDTO => ({ key, type, fields, required: true, default: 'DO_NOT_READ_DEFAULT', description: '' })
function argv(code: string): string[] {
  // The shell executes only the local stub; no executable named curl is resolved.
  return execFileSync('/bin/sh', ['-c', `curl() { printf '%s\\n' "$@"; }\n${code}`], { env: { BASE_URL: 'https://example.invalid', TOKEN: 'placeholder', PATH: '' }, encoding: 'utf8' }).trimEnd().split('\n')
}
it('builds callable task examples using typed placeholders and recursive declared objects only', () => {
  const d = cloneWorkflow(richWorkflow)
  d.workflow_id = 'id/中文'; d.config = { secret: 'DO_NOT_READ_CONFIG' }; d.secrets = { secret: { env: 'DO_NOT_READ_ENV' } }
  d.inputs = [field('str', 'str'), field('int', 'int'), field('float', 'float'), field('bool', 'bool'), field('json', 'json'), field('list', 'list'), field('object', 'object', [field('child', 'str')])]
  const examples = buildWorkflowApiExamples(d)
  expect(examples.map(example => example.key)).toEqual(['task', 'stream', 'publish'])
  const args = argv(examples[0]!.code)
  expect(args).toContain('https://example.invalid/api/v1/workflows/id%2F%E4%B8%AD%E6%96%87/tasks')
  expect(args).toContain('Authorization: Bearer placeholder')
  expect(JSON.parse(args[args.indexOf('-d') + 1]!)).toEqual({ str: '示例文本', int: 1, float: 0.5, bool: true, json: {}, list: [], object: { child: '示例文本' } })
  expect(JSON.stringify(examples)).not.toMatch(/DO_NOT_READ/)
  expect(examples.every(example => example.code.includes('$BASE_URL') && example.code.includes('$TOKEN'))).toBe(true)
})
it('preserves hostile-looking field names as data through real shell parsing', () => {
  const d = cloneWorkflow(richWorkflow)
  d.inputs = [field("owner'$(printf UNSAFE)", 'str'), field('back`printf BAD`', 'int'), field('line\nbreak', 'bool'), field('__proto__', 'str')]
  const args = argv(buildWorkflowApiExamples(d)[0]!.code)
  const value = JSON.parse(args[args.indexOf('-d') + 1]!)
  expect(value["owner'$(printf UNSAFE)"]).toBe('示例文本')
  expect(value['back`printf BAD`']).toBe(1); expect(value['line\nbreak']).toBe(true)
  expect(Object.prototype.hasOwnProperty.call(value, '__proto__')).toBe(true)
  expect(value.__proto__).toBe('示例文本')
  expect(args.filter(arg => arg === '-d')).toHaveLength(1)
})
it('offers chat publication only and never presents a task call as a pinned run', () => {
  const d = cloneWorkflow(richWorkflow); d.kind = 'chat'
  const examples = buildWorkflowApiExamples(d)
  expect(examples.map(example => example.key)).toEqual(['publish'])
  expect(argv(examples[0]!.code)).toContain('https://example.invalid/api/v1/workflows/rich/publish')
})
