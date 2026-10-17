import { expect, it } from 'vitest'
import { nodeSummary, executionSummary } from '@/workflow/nodePresentation'
import type { NodeV2DTO } from '@/workflow/v2Model'
import type { CanvasExecution } from '@/workflow/v2RunOverlay'
function node(type: string, config = {}, inputs = {}): NodeV2DTO { return { key: 'node', type, name: 'name', config, inputs, outputs: [], is_answer: false } }
it('uses explicit model binding and never invents a resource default', () => {
 expect(nodeSummary(node('llm', { provider_ref: 'provider/model', model_name: 'unused' }))).toBe('provider/model')
 expect(nodeSummary(node('react', { model_name: 'local-model' }))).toBe('local-model')
 expect(nodeSummary(node('llm'))).toBe('模型未配置')
})
it('shows only a static HTTP origin, hiding userinfo, path, every query and fragment', () => {
 const summary = nodeSummary(node('http', {}, { method: 'post', url: 'https://user:private@example.test/token-in-path?token=secret&safe=x#private-fragment' }))
 expect(summary).toBe('POST · https://example.test/…')
 for (const secret of ['user', 'private', 'token-in-path', 'token=', 'secret', 'safe=', '#']) expect(summary).not.toContain(secret)
})
it.each(['${secrets.url}', 'https://example.test/${secrets.path}', 'not a URL', 'javascript:password', { ref: ['secrets', 'url'] }, undefined])('does not render unsafe or dynamic URLs: %j', url => {
 const result = nodeSummary(node('http', {}, { method: { ref: ['input', 'method'] }, url }))
 expect(result).not.toContain('secrets'); expect(result).not.toContain('password'); expect(result).not.toContain('example.test')
 expect(result).toMatch(/动态|未配置|不可用/)
})
it('summarizes code without disclosing it and preserves pin, Loop and output semantics', () => {
 expect(nodeSummary(node('python', { code: 'secret = "NEVER_RENDER"\nreturn {}' }))).toBe('Python 代码 · 2 行')
 expect(nodeSummary(node('subworkflow', { workflow_id: 'child', version: 7 }))).toBe('child · pin v7')
 expect(nodeSummary(node('subworkflow', { workflow_id: 'child' }))).toContain('未钉选')
 expect(nodeSummary(node('loop', { body: ['one', 'two'], parallel: true, max_iterations: 0 }))).toBe('并行 foreach · 2 个成员 · 上限 0')
 expect(nodeSummary(node('loop', { body: [], while: true }))).toContain('while')
 expect(nodeSummary(node('output', {}, { answer: { ref: ['nodes', 'one', 'outputs', 'value'] }, score: 0 }))).toBe('结果 · answer、score')
 expect(nodeSummary(node('future_plugin', { api_key: 'DO_NOT_SHOW' }))).not.toContain('DO_NOT_SHOW')
})
it('counts every invocation, retaining failures and running instances after another succeeds', () => {
 const instances = ['failed', 'running', 'success', 'skipped'].map((status, index) => ({ instance_id: `run:${index}`, execution_id: String(index), status, iteration_index: index, sub_run_id: index === 3 ? 'child' : null }) as CanvasExecution)
 expect(executionSummary(instances)).toEqual({ total: 4, failed: 1, running: 1, success: 1, other: 1 })
 expect(executionSummary([])).toEqual({ total: 0, failed: 0, running: 0, success: 0, other: 0 })
})
