// @vitest-environment happy-dom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h, reactive } from 'vue'
import request from '@/utils/request'
import { useWorkflowSnippet } from '@/composables/useWorkflowSnippet'
import WorkflowSnippetDialog from '@/views/workflow/WorkflowSnippetDialog.vue'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import { document, exported, prepared } from '../fixtures/snippet'
import golden from '../fixtures/workflow-snippet.json'
vi.mock('element-plus', () => ({ ElMessage: { error: vi.fn() } }))
vi.mock('@/utils/authStorage', () => ({ getUserToken: () => 'offline', clearAuth: vi.fn() }))
vi.mock('@/composables/useAuth', () => ({ refreshUserToken: vi.fn(), resetAuthState: vi.fn() }))
const originalAdapter = request.defaults.adapter
const wrappers: ReturnType<typeof mount>[] = []
afterEach(() => { wrappers.splice(0).forEach(w => w.unmount()); request.defaults.adapter = originalAdapter; vi.unstubAllGlobals() })
function mounted(mode: 'copy' | 'paste') {
  const capture = reactive({ definition: cloneWorkflow(richWorkflow), selectedNodeKeys: ['body_a'], canEdit: true, inputReady: true, anchor: { x: 0, y: 0 } })
  let state!: ReturnType<typeof useWorkflowSnippet>; const applied: unknown[] = []
  const Harness = defineComponent({ setup() { state = useWorkflowSnippet({ capture: () => capture, applyPatch: patch => applied.push(patch) }); state.open(mode); return () => h(WorkflowSnippetDialog, { state }) } })
  const wrapper = mount(Harness, { global: { stubs: { 'el-dialog': { props: ['modelValue'], template: '<section v-if="modelValue"><slot/><slot name="footer"/></section>' } } } }); wrappers.push(wrapper)
  return { wrapper, state, applied }
}
describe('snippet panel user interactions', () => {
  it('shows expansion, omitted edges, dependencies, pin warnings and manual clipboard fallback', async () => {
    request.defaults.adapter = async config => ({ config, status: 200, statusText: '', headers: {}, data: { code: 200, message: 'ok', data: exported() } })
    vi.stubGlobal('navigator', { clipboard: { writeText: vi.fn().mockRejectedValue('denied') } })
    const h = mounted('copy'); await h.wrapper.get('[data-testid="snippet-export"]').trigger('click'); await flushPromises()
    expect(h.wrapper.text()).toContain('loop_a'); expect(h.wrapper.text()).toContain('END'); expect(h.wrapper.text()).toContain('input/query/text'); expect(h.wrapper.text()).toContain('pin fixed')
    await h.wrapper.get('[data-testid="snippet-copy-json"]').trigger('click'); await flushPromises()
    expect(h.wrapper.text()).toContain('手动复制')
    expect((h.wrapper.get('[data-testid="snippet-copy-text"]').element as HTMLTextAreaElement).readOnly).toBe(true)
  })
  it('requires an explicit same-name full-path selection, re-prepares, and applies once', async () => {
    request.defaults.adapter = async config => { const bindings = JSON.parse(config.data).bindings; return { config, status: 200, statusText: '', headers: {}, data: { code: 200, message: 'ok', data: prepared(bindings.length > 0) } } }
    const h = mounted('paste'); await h.wrapper.get('[data-testid="snippet-paste-text"]').setValue(JSON.stringify(document()))
    await h.wrapper.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    expect(h.wrapper.get('[data-testid="snippet-binding-0"]').element).toHaveProperty('value', '')
    expect(h.wrapper.get('[data-testid="snippet-apply"]').attributes('disabled')).toBeDefined()
    await h.wrapper.get('[data-testid="snippet-binding-0"]').setValue(JSON.stringify(['input', 'query', 'text']))
    expect(h.wrapper.get('[data-testid="snippet-apply"]').attributes('disabled')).toBeDefined()
    await h.wrapper.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    expect(h.wrapper.text()).toContain('connect manually'); expect(h.wrapper.text()).toContain('copied')
    await h.wrapper.get('[data-testid="snippet-apply"]').trigger('click'); h.state.apply()
    expect(h.applied).toHaveLength(1)
  })
  it('local invalid JSON and cancellation never change the draft', async () => {
    const h = mounted('paste'); await h.wrapper.get('[data-testid="snippet-paste-text"]').setValue('{')
    await h.wrapper.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    expect(h.wrapper.text()).toMatch(/JSON|片段/); expect(h.applied).toEqual([])
    await h.wrapper.get('[data-testid="snippet-close"]').trigger('click')
    expect(h.state.visible.value).toBe(false); expect(h.state.pasteText.value).toBe('')
  })
})


describe('actual backend received candidate eligibility', () => {
  it.each(['ordinary', 'body', 'edge', 'boundary', 'prebody', 'prebody_false', 'items', 'whilebody', 'mixed', 'separate', 'multiple', 'two_loops'] as const)('%s offers legal complete-path options at every rebuilt use', async name => {
    const received = golden.eligibility[name]
    request.defaults.adapter = async config => ({ config, status: 200, statusText: 'OK', headers: {}, data: JSON.stringify(received.missing) })
    const h = mounted('paste')
    await h.wrapper.get('[data-testid="snippet-paste-text"]').setValue(JSON.stringify(received.snippet))
    await h.wrapper.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    for (const [index, requirement] of received.missing.data.requirements.entries()) {
      const options = h.wrapper.get(`[data-testid="snippet-binding-${index}"]`).findAll('option')
      const paths = options.map(option => option.attributes('value'))
      expect(paths).not.toContain(JSON.stringify(['nodes', 'body_a', 'outputs', 'value']))
      expect(paths).not.toContain(JSON.stringify(['nodes', 'body_b', 'meta', 'finished_at']))
      expect(paths).toContain(JSON.stringify(['nodes', 'before', 'outputs', 'value']))
      const eligible = !['ordinary', 'prebody', 'items', 'mixed'].includes(name) && requirement.path[1] !== 'outer'
      const indexOptions = options.filter(option => option.attributes('value') === JSON.stringify(['sys', 'iteration_index']))
      const itemOptions = options.filter(option => option.attributes('value') === JSON.stringify(['sys', 'iteration_item']))
      expect(indexOptions).toHaveLength(eligible ? 1 : 0)
      expect(itemOptions).toHaveLength(eligible && name !== 'whilebody' ? 1 : 0)
      if (eligible) {
        expect(indexOptions[0]!.text()).toContain('loop_copy')
        expect(indexOptions[0]!.text()).not.toMatch(/loop_body loop$/)
        if (name === 'two_loops') expect(indexOptions[0]!.text()).toContain('second')
      }
    }
  })
})
