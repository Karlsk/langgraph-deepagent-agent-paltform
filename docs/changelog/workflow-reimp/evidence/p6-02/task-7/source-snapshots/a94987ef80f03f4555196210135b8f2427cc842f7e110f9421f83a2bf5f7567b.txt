// @vitest-environment happy-dom
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import type { Component } from 'vue'
import type { InternalAxiosRequestConfig } from 'axios'
import request from '@/utils/request'
import NodeDebugPanel from '@/views/workflow/panel/NodeDebugPanel.vue'

const golden = JSON.parse(readFileSync(resolve(__dirname, '../fixtures/workflow-node-debug.json'), 'utf8'))

vi.mock('element-plus', () => ({ ElMessage: { error: vi.fn() } }))
vi.mock('@/utils/authStorage', () => ({ getUserToken: () => 'offline', clearAuth: vi.fn() }))
vi.mock('@/composables/useAuth', () => ({ refreshUserToken: vi.fn(), resetAuthState: vi.fn() }))
vi.mock('@/router', () => ({ default: { currentRoute: { value: { name: 'workflow-design' } }, replace: vi.fn() } }))
const wrappers: VueWrapper[] = []
const originalAdapter = request.defaults.adapter
afterEach(() => { wrappers.splice(0).forEach(w => w.unmount()); request.defaults.adapter = originalAdapter; vi.restoreAllMocks() })

describe('backend PG router goldens through mounted panel and real Axios envelope', () => {
  it.each(['success', 'failed', 'incomplete'] as const)('preserves original draft and displays actual backend %s', async kind => {
    const wire = structuredClone(golden[kind])
    const original = structuredClone(wire.original_definition)
    const calls: InternalAxiosRequestConfig[] = []
    const storage = vi.spyOn(Storage.prototype, 'setItem')
    request.defaults.adapter = async config => {
      calls.push(config)
      return { config, status: 200, statusText: 'OK', headers: {}, data: config.url?.endsWith('/prepare') ? wire.prepare : wire.result }
    }
    const panel = mount(NodeDebugPanel as Component, { props: { definition: original, nodeKey: 'emit', canEdit: true, draftInvalid: false } })
    wrappers.push(panel)
    await panel.get('[data-testid="debug-prepare"]').trigger('click')
    await flushPromises()
    expect(JSON.parse(calls[0].data)).toEqual({ definition: original })
    expect(panel.text()).toContain('input/sample')
    await panel.get('[data-testid="debug-binding-0"]').setValue(JSON.stringify(wire.bindings[0].value))
    await panel.get('[data-testid="debug-execute"]').trigger('click')
    await flushPromises()
    const sent = JSON.parse(calls[1].data)
    expect(sent.definition).toEqual(wire.prepare.data.definition)
    expect(sent.definition_hash).toBe(wire.prepare.data.definition_hash)
    expect(sent.bindings).toEqual(wire.bindings)
    expect(sent.definition.nodes[0].config.sandboxed).toBe(true)
    expect(original).toEqual(wire.original_definition)
    expect(original.nodes[0].config.sandboxed).toBe(false)
    expect(panel.text()).toContain(kind === 'failed' ? '失败' : '成功')
    if (kind === 'incomplete') expect(panel.text()).toContain('过程不完整')
    if (kind === 'success') expect(panel.text()).toContain(wire.bindings[0].value)
    expect(panel.findAll('[data-testid="debug-node"]')).toHaveLength(wire.result.data.nodes.length)
    expect(panel.findAll('[data-testid="debug-run"]')).toHaveLength(wire.result.data.runs.length)
    expect(calls.map(c => c.method)).toEqual(['post', 'post'])
    expect(calls[1].timeout).toBe((wire.prepare.data.limits.timeout_seconds + 15) * 1000)
    expect(storage).not.toHaveBeenCalled()
  })
})
