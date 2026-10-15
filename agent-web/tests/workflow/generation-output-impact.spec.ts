import { expect, it } from 'vitest'
import { generationOutputImpact } from '@/workflow/generationOutputImpact'
import { createBlankWorkflow } from '@/workflow/v2Model'
it('reports only actual disappearing output bindings and preserves escaped/static text', () => {
  const d = createBlankWorkflow('impact', 'task')
  d.nodes = [
    { key: 'generate', name: '', type: 'llm', inputs: { user_prompt: 'generate' }, config: {}, outputs: [], is_answer: false },
    { key: 'out', name: '', type: 'output', inputs: { summary: { ref: ['nodes', 'generate', 'outputs', 'response'] }, escaped: '$${nodes.generate.outputs.response}', result: '${nodes.generate.outputs.result.summary}' }, config: {}, outputs: [], is_answer: false },
    { key: 'python', name: '', type: 'python', inputs: {}, config: { code: 'def main(): return {"text": "${nodes.generate.outputs.response}"}' }, outputs: [], is_answer: false },
  ]
  const original = JSON.stringify(d)
  expect(generationOutputImpact(d, 'generate', 'structured')).toEqual(['nodes/1/inputs/summary'])
  expect(generationOutputImpact(d, 'generate', 'text')).toEqual(['nodes/1/inputs/result'])
  expect(JSON.stringify(d)).toBe(original)
})
