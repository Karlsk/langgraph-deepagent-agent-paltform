import { expect, it } from 'vitest'
import { loopContainerGeometry, moveLoopWithMembers, setLoopMembership } from '@/workflow/loopLayout'
import { richWorkflow } from '../fixtures/workflow-v2'

it('moves each selected container/member exactly once, preserving body, edges and unknown layout fields', () => {
  const initial = structuredClone(richWorkflow)
  initial.ui_layout.nodes!.body_a!.opaque = { flag: false }
  const next = moveLoopWithMembers(initial, 'loop_a', { x: 100, y: -50 }, ['loop_a', 'body_a', 'body_a'])
  expect(next.ui_layout.nodes?.loop_a).toEqual({ x: 130, y: -10 })
  expect(next.ui_layout.nodes?.body_a).toEqual({ x: 150, y: 10, opaque: { flag: false } })
  expect(next.nodes).toEqual(initial.nodes); expect(next.edges).toEqual(initial.edges)
  expect(initial.ui_layout.nodes?.body_a?.x).toBe(50)
})
it('expands several selected loops with finite fallback coordinates and rejects invalid moves', () => {
  const initial = structuredClone(richWorkflow)
  initial.nodes.push({ ...structuredClone(initial.nodes[1]!), key: 'second_loop', config: { body: ['spare'] } }, { ...structuredClone(initial.nodes[2]!), key: 'spare' })
  const next = moveLoopWithMembers(initial, 'loop_a', { x: 10, y: 20 }, ['second_loop', 'body_a'])
  expect(next.ui_layout.nodes?.second_loop).toMatchObject({ x: 610, y: 20 })
  expect(next.ui_layout.nodes?.spare).toMatchObject({ x: 10, y: 220 })
  expect(() => moveLoopWithMembers(initial, 'loop_a', { x: Infinity, y: 0 }, [])).toThrow()
  expect(() => moveLoopWithMembers(initial, 'absent', { x: 0, y: 0 }, [])).toThrow()
  expect(() => moveLoopWithMembers(initial, 'loop_a', { x: 0, y: 0 }, ['absent'])).toThrow()
})
it('keeps incomplete explicit bodies as drafts, clones them and applies position/body atomically', () => {
  const initial = structuredClone(richWorkflow)
  initial.nodes.push({ ...structuredClone(initial.nodes[2]!), key: 'spare' })
  const next = setLoopMembership(initial, 'loop_a', ['body_a', 'spare'], { spare: { x: 42, y: 43 } })
  expect(next.nodes[1]!.config.body).toEqual(['body_a', 'spare'])
  expect(next.ui_layout.nodes?.spare).toEqual({ x: 42, y: 43 })
  expect(next.edges).toEqual(initial.edges)
  expect(initial.nodes[1]!.config.body).toEqual(['body_a'])
  expect(loopContainerGeometry(next, 'loop_a').width).toBeGreaterThanOrEqual(260)
})
it.each(['duplicate', 'missing', 'nested', 'shared', 'output', 'crossing', 'fanout', 'cycle'])('rejects %s membership with an actionable path and zero mutation', scenario => {
  const initial = structuredClone(richWorkflow)
  initial.nodes.push({ ...structuredClone(initial.nodes[2]!), key: 'spare' }, { ...structuredClone(initial.nodes[2]!), key: 'last' })
  let members = ['body_a', 'spare', 'last']
  if (scenario === 'duplicate') members = ['body_a', 'body_a']
  if (scenario === 'missing') members = ['missing']
  if (scenario === 'nested') members = ['loop_a']
  if (scenario === 'shared') initial.nodes.push({ ...structuredClone(initial.nodes[1]!), key: 'second_loop', config: { body: ['spare'] } })
  if (scenario === 'output') initial.nodes.find(node => node.key === 'spare')!.type = 'output'
  if (scenario === 'crossing') initial.edges.push({ source: 'fetch', target: 'body_a', condition: null, label: null })
  if (scenario === 'fanout' || scenario === 'cycle') initial.edges.push({ source: 'body_a', target: 'spare', condition: null, label: null })
  if (scenario === 'fanout') initial.edges.push({ source: 'body_a', target: 'last', condition: null, label: null })
  if (scenario === 'cycle') initial.edges.push({ source: 'spare', target: 'body_a', condition: null, label: null })
  const before = structuredClone(initial)
  let field = ''
  try { setLoopMembership(initial, 'loop_a', members, {}) } catch (error) { field = (error as { field: string }).field }
  expect(field).toMatch(/^(nodes\/1\/config\/body|edges\/\d+)$/)
  expect(initial).toEqual(before)
})
