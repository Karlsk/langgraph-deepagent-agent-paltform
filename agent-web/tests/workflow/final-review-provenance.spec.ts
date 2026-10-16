import { expect, it, vi } from 'vitest'
import { useWorkflowDesignerV2 } from '@/composables/useWorkflowDesignerV2'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
vi.mock('@/api/workflow', () => ({ getWorkflow: vi.fn(async () => structuredClone(richWorkflow)) }))
vi.mock('@/utils/notify', () => ({ notifySuccess: vi.fn() }))
it('a stale graph moving a node must preserve a newer document node rename through the actual coordinator', async () => {
 const state = useWorkflowDesignerV2(); await state.load('rich')
 const oldNodes = state.nodes.value.map(node => ({ ...node, position: { ...node.position } }))
 const newer = cloneWorkflow(state.definition.value!)
 newer.nodes[0].name = 'Later document rename'
 state.updateDefinition(newer)
 oldNodes[0].position = { x: 80, y: 90 }
 state.updateNodes(oldNodes)
 expect(state.definition.value!.nodes[0].name).toBe('Later document rename')
 expect(state.definition.value!.ui_layout.nodes!.fetch).toEqual({ x: 80, y: 90 })
})
