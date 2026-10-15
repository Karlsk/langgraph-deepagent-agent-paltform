// @vitest-environment happy-dom
import { advancedEditor, advancedValue, bindingField } from '../helpers/bindingEditor'
import { describe, expect, it } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createBlankWorkflow, type FieldDefDTO } from '@/workflow/v2Model'
import HttpNodeForm from '@/views/workflow/panel/HttpNodeForm.vue'
describe('HTTP v2 ports', () => {
  it('round-trips headers as structured input without inventing v1 config fields', async () => {
    const inputs = { url: 'https://example.test', headers: { Authorization: 'Bearer ${config.token}', 'X-Count': 1 } }
    const wrapper = mount(HttpNodeForm, { props: { config: { timeout: 7, max_retries: 2 }, inputs } })
    await advancedEditor(wrapper, 'inputs-headers')
    expect(JSON.parse((wrapper.get('[data-testid="inputs-headers"]').element as HTMLTextAreaElement).value)).toEqual(inputs.headers)
    await advancedValue(wrapper, 'inputs-headers', '{"X-Next": {"ref":["input","token"]}}')
    expect(wrapper.emitted('update:inputs')?.[0]).toEqual([{ ...inputs, headers: { 'X-Next': { ref: ['input', 'token'] } } }])
    expect(wrapper.emitted('update:config')).toBeUndefined()
    expect(wrapper.html()).not.toContain('body_template')
    expect(wrapper.html()).not.toContain('response_path')
  })
  it('retains invalid JSON with a blocking validity event, then recovers', async () => {
    const wrapper = mount(HttpNodeForm, { props: { config: {}, inputs: { headers: {} } } })
    await advancedValue(wrapper, 'inputs-headers', '{broken')
    expect(wrapper.emitted('update:inputs')).toBeUndefined()
    expect(wrapper.emitted('draft-validity')?.at(-1)).toEqual([true])
    expect((wrapper.get('[data-testid="inputs-headers"]').element as HTMLTextAreaElement).value).toBe('{broken')
    await advancedValue(wrapper, 'inputs-headers', '{}')
    expect(wrapper.emitted('draft-validity')?.at(-1)).toEqual([false])
  })
  it('edits transport config without discarding unseen fields', async () => {
    const wrapper = mount(HttpNodeForm, { props: { config: { timeout: 7, max_retries: 2, mock_enabled: true }, inputs: {} } })
    await advancedValue(wrapper, 'config-mock_responses', '{"GET https://example.test":"ok"}')
    expect(wrapper.emitted('update:config')?.[0]).toEqual([{ timeout: 7, max_retries: 2, mock_enabled: true, mock_responses: { 'GET https://example.test': 'ok' } }])
  })
  it('synchronizes external inputs and disables readonly editing', async () => {
    const wrapper = mount(HttpNodeForm, { props: { config: {}, inputs: { headers: {} } } })
    await advancedEditor(wrapper, 'inputs-headers')
    await wrapper.setProps({ inputs: { headers: { X: 'new' } }, readonly: true })
    expect(JSON.parse((wrapper.get('[data-testid="inputs-headers"]').element as HTMLTextAreaElement).value)).toEqual({ X: 'new' })
    expect(wrapper.get('[data-testid="inputs-headers"]').attributes('readonly')).toBeDefined()
    await wrapper.get('[data-testid="inputs-headers"]').setValue('{}')
    expect(wrapper.emitted('update:inputs')).toBeUndefined()
  })
})


describe('HTTP ordinary form', () => {
  it('offers only implemented methods and keeps URL/config siblings through typed edits', async () => {
    const w = mount(HttpNodeForm, { props: { config: { timeout: 3, future: { keep: true } }, inputs: { url: 'https://example.test', method: 'GET' } } })
    const method = w.get('[data-testid="inputs-method"]')
    expect(method.element.tagName).toBe('SELECT')
    expect(method.findAll('option').map(item => item.attributes('value'))).toEqual(['GET', 'POST', 'PUT', 'DELETE'])
    await method.setValue('PUT')
    expect(w.emitted('update:inputs')?.at(-1)).toEqual([{ url: 'https://example.test', method: 'PUT' }])
    await w.get('[data-testid="config-timeout"]').setValue('0.5')
    expect(w.emitted('update:config')?.at(-1)).toEqual([{ timeout: 0.5, future: { keep: true } }])
    expect(w.get('[data-testid="config-verify_ssl"]').attributes('type')).toBe('checkbox')
  })
  it('adds true header/query/body values and stores only the chosen declared secret reference', async () => {
    const definition = { ...createBlankWorkflow('http', 'task'), secrets: { token: { env: 'UNREAD_SECRET' } } }
    const w = mount(HttpNodeForm, { props: { definition, config: {}, inputs: { headers: { Authorization: 'old', 'X-Number': 4 }, query: { count: 0 }, body: { enabled: true, message: 'old' } } } })
    expect(bindingField(w, 'inputs-headers-X-Number').text()).toContain('高级')
    expect(w.emitted('update:inputs')).toBeUndefined()
    await w.get('[data-testid="inputs-headers-Authorization-secret"]').setValue('token')
    expect(w.emitted('update:inputs')?.at(-1)?.[0]).toMatchObject({ headers: { Authorization: { ref: ['secrets', 'token'] }, 'X-Number': 4 }, query: { count: 0 } })
    await w.get('[data-testid="inputs-body-message"]').setValue('quote "x"\nline')
    expect(w.emitted('update:inputs')?.at(-1)?.[0]).toMatchObject({ body: { enabled: true, message: 'quote "x"\nline' } })
    await w.get('[data-testid="inputs-body-enabled"]').setValue(false)
    expect(w.emitted('update:inputs')?.at(-1)?.[0]).toMatchObject({ body: { enabled: false, message: 'old' } })
    expect(w.text()).not.toContain('UNREAD_SECRET')
  })
  it('explains params priority and preserves both aliases when editing one query field', async () => {
    const w = mount(HttpNodeForm, { props: { config: {}, inputs: { params: { a: 1 }, query: { b: false } } } })
    expect(w.get('[data-testid="http-query-priority"]').text()).toContain('params')
    await w.get('[data-testid="inputs-query-b"]').setValue(true)
    expect(w.emitted('update:inputs')?.at(-1)).toEqual([{ params: { a: 1 }, query: { b: true } }])
  })
  it('requires explicit acceptance for mock schema suggestions and preserves fixed output declarations', async () => {
    const w = mount(HttpNodeForm, { props: { config: { mock_enabled: true, mock_responses: { 'GET https://example.test': '{"count":0,"enabled":false,"text":"quoted"}' } }, inputs: {}, outputs: [] } })
    await w.get('[data-testid="http-infer-response"]').trigger('click')
    expect(w.emitted('update:outputs')).toBeUndefined()
    expect(w.get('[data-testid="http-response-suggestion"]').text()).toContain('count')
    await w.get('[data-testid="http-accept-response"]').trigger('click')
    const outputs = w.emitted('update:outputs')?.at(-1)?.[0] as FieldDefDTO[]
    expect(outputs.map(field => [field.key, field.type])).toEqual([['status_code', 'int'], ['url', 'str'], ['response', 'object']])
    expect(outputs[2].fields?.map(field => [field.key, field.type])).toEqual([['count', 'int'], ['enabled', 'bool'], ['text', 'str']])
    await w.setProps({ outputs })
    await flushPromises()
    await w.get('[data-testid="http-response-type"]').setValue('json')
    expect(w.emitted('update:outputs')?.at(-1)?.[0]).toMatchObject([{ key: 'status_code', type: 'int' }, { key: 'url', type: 'str' }, { key: 'response', type: 'json' }])
  })
})

it('repairs a response field default while leaving conflicting fixed declarations intact', async () => {
  const outputs: FieldDefDTO[] = [{ key: 'status_code', type: 'str', required: true, description: '' }, { key: 'url', type: 'str', required: true, description: '' }, { key: 'response', type: 'object', required: true, description: '', fields: [{ key: 'count', type: 'int', required: true, default: 0, description: '' }] }]
  const w = mount(HttpNodeForm, { props: { config: {}, inputs: {}, outputs } })
  expect(w.get('[data-testid="http-output-conflict"]').text()).toContain('原声明已保留')
  await w.get('[data-testid="field-http-response-count-default"]').setValue('{ unfinished')
  expect(w.emitted('draft-validity')?.at(-1)).toEqual([true])
  await w.get('[data-testid="field-http-response-count-default"]').setValue('1')
  const changed = w.emitted('update:outputs')?.at(-1)?.[0] as FieldDefDTO[]
  expect(changed[0]).toEqual(outputs[0])
  expect(changed[2].fields?.[0].default).toBe(1)
  expect(w.emitted('draft-validity')?.at(-1)).toEqual([false])
})

it('inserts a header template and a query reference without converting neighboring values', async () => {
  const definition = createBlankWorkflow('http', 'task')
  const inputs = { headers: { X: 'prefix ', Stable: 'kept' }, query: { cursor: 0, enabled: false } }
  const w = mount(HttpNodeForm, { props: { definition, config: {}, inputs } })
  const header = bindingField(w, 'inputs-headers-X')
  await header.get('[data-testid="binding-mode"]').setValue('template')
  await header.get('[data-testid="variable-path"]').setValue('["sys","run_id"]')
  await header.get('[data-testid="insert-template"]').trigger('click')
  expect(w.emitted('update:inputs')?.at(-1)?.[0]).toEqual({ ...inputs, headers: { X: 'prefix ${sys.run_id}', Stable: 'kept' } })
  const query = bindingField(w, 'inputs-query-cursor')
  await query.get('[data-testid="binding-mode"]').setValue('ref')
  await query.get('[data-testid="variable-path"]').setValue('["sys","run_id"]')
  await query.get('[data-testid="insert-ref"]').trigger('click')
  expect(w.emitted('update:inputs')?.at(-1)?.[0]).toEqual({ ...inputs, query: { cursor: { ref: ['sys', 'run_id'] }, enabled: false } })
})
