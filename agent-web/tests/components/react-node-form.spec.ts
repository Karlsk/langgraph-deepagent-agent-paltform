// @vitest-environment happy-dom
import { beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import ReactNodeForm from '@/views/workflow/panel/ReactNodeForm.vue'

const resources = vi.hoisted(() => ({ listMcpServers: vi.fn(), listToolCatalog: vi.fn(), callMcpServerTool: vi.fn() }))
vi.mock('@/api/mcp', () => resources)
vi.mock('@/api/provider', () => ({ listProviders: vi.fn().mockResolvedValue([]), listAllProviderModels: vi.fn().mockResolvedValue([]) }))
const servers = [
  { name: 'alpha', enabled: true, env: { TOKEN: 'must-not-copy' }, headers: { Authorization: 'must-not-render' }, url: 'https://private-endpoint' },
  { name: 'beta', enabled: true }, { name: 'disabled', enabled: false },
]
const catalog = [{ name: 'builtin', source: 'builtin' }, { name: 'alpha__echo', source: 'mcp', server: 'alpha' }, { name: 'beta__echo', source: 'mcp', server: 'beta' }]
beforeEach(() => { vi.clearAllMocks(); resources.listMcpServers.mockResolvedValue(servers); resources.listToolCatalog.mockResolvedValue(catalog) })
const stubs = { ElSelect: true, ElOption: true, ElOptionGroup: true }
function form(config: Record<string, unknown>, inputs: Record<string, unknown>) {
  return mount(defineComponent({ components: { ReactNodeForm }, setup: () => ({ config: ref(config), inputs: ref(inputs) }), template: '<ReactNodeForm :config="config" :inputs="inputs" @update:config="config = $event" @update:inputs="inputs = $event" />' }), { global: { stubs } })
}
it('uses existing canonical tool names and updates only the owned names/server fields', async () => {
  const w = form({ provider_ref: 'offline/model', max_iterations: 4, temperature: 0 }, { user_prompt: 'tools', messages: [], tools: ['missing__old', '${config.dynamic_tool}'] })
  await flushPromises()
  await w.get('[data-testid="react-tool-alpha__echo"]').setValue(true)
  expect(w.getComponent(ReactNodeForm).props('inputs')!.tools).toEqual(['missing__old', '${config.dynamic_tool}', 'alpha__echo'])
  await w.get('[data-testid="react-server-beta"]').setValue(true)
  expect(w.getComponent(ReactNodeForm).props('config')).toEqual({ provider_ref: 'offline/model', max_iterations: 4, temperature: 0, mcp_servers: ['beta'] })
  await w.get('[data-testid="config-max_iterations"]').setValue('3')
  expect(w.getComponent(ReactNodeForm).props('config')).toMatchObject({ max_iterations: 3, temperature: 0, mcp_servers: ['beta'] })
  expect(w.text()).not.toContain('must-not-copy')
  expect(w.text()).not.toContain('must-not-render')
  expect(w.html()).not.toContain('private-endpoint')
  expect(resources.callMcpServerTool).not.toHaveBeenCalled()
})
it('keeps disabled/missing selections visible and allows explicit removal without clearing unrelated values', async () => {
  const w = form({ mcp_servers: ['disabled', 'missing'] }, { user_prompt: 'kept', tools: ['missing__old'] })
  await flushPromises()
  expect(w.get('[data-testid="react-server-disabled"]').attributes('disabled')).toBeUndefined()
  expect(w.text()).toContain('不可用')
  await w.get('[data-testid="react-server-disabled"]').setValue(false)
  expect(w.getComponent(ReactNodeForm).props('config').mcp_servers).toEqual(['missing'])
  expect(w.getComponent(ReactNodeForm).props('inputs')!.tools).toEqual(['missing__old'])
})
it('retries directory failure and preserves a whole advanced tools reference until explicit replacement', async () => {
  resources.listToolCatalog.mockRejectedValueOnce(new Error('offline'))
  const tools = { ref: ['config', 'tool_names'] }
  const w = form({ mcp_servers: ['alpha'] }, { user_prompt: 'kept', tools })
  await flushPromises()
  expect(w.get('[data-testid="react-resources-error"]').text()).toContain('保留')
  expect(w.getComponent(ReactNodeForm).props('inputs')!.tools).toEqual(tools)
  await w.get('[data-testid="react-resources-refresh"]').trigger('click')
  await flushPromises()
  expect(w.get('[data-testid="react-tool-alpha__echo"]').attributes('disabled')).toBeDefined()
  await w.get('[data-testid="react-tools-use-list"]').trigger('click')
  await w.get('[data-testid="react-tool-alpha__echo"]').setValue(true)
  expect(w.getComponent(ReactNodeForm).props('inputs')).toEqual({ user_prompt: 'kept', tools: ['alpha__echo'] })
})
it('readonly resources never emit changes', async () => {
  const w = mount(ReactNodeForm, { props: { readonly: true, config: { mcp_servers: [] }, inputs: { tools: [] } }, global: { stubs } })
  await flushPromises()
  expect(w.get('[data-testid="react-tool-builtin"]').attributes('disabled')).toBeDefined()
  await w.get('[data-testid="react-server-beta"]').setValue(true)
  expect(w.emitted('update:config')).toBeUndefined()
})

it('preserves advanced tool list entries and independent resources across directory failures', async () => {
  resources.listMcpServers.mockRejectedValueOnce(new Error('offline'))
  const expression = { ref: ['config', 'one_tool'] }
  const w = form({ mcp_servers: ['beta'], temperature: 0 }, { tools: [expression, 'builtin'] })
  await flushPromises()
  expect(w.get('[data-testid="react-tool-alpha__echo"]').attributes('disabled')).toBeDefined()
  await w.get('[data-testid="react-tool-builtin"]').setValue(false)
  expect(w.getComponent(ReactNodeForm).props('inputs')!.tools).toEqual([expression])
  expect(w.getComponent(ReactNodeForm).props('config').mcp_servers).toEqual(['beta'])
  await w.get('[data-testid="react-resources-refresh"]').trigger('click')
  await flushPromises()
  await w.get('[data-testid="react-tool-beta__echo"]').setValue(true)
  expect(w.getComponent(ReactNodeForm).props('inputs')!.tools).toEqual([expression, 'beta__echo'])
})
it('treats malformed successful directory responses as unavailable without an unhandled rejection', async () => {
  resources.listMcpServers.mockResolvedValueOnce({})
  resources.listToolCatalog.mockResolvedValueOnce([null])
  const w = form({ mcp_servers: ['beta'] }, { tools: ['builtin'] })
  await flushPromises()
  expect(w.get('[data-testid="react-resources-error"]').text()).toContain('保留')
  expect(w.getComponent(ReactNodeForm).props('inputs')!.tools).toEqual(['builtin'])
})
