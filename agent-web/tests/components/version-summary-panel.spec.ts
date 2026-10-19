// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import Panel from '@/views/workflow/panel/VersionSummaryPanel.vue'
const api = vi.hoisted(() => ({ listWorkflowVersions: vi.fn() }))
vi.mock('@/api/workflow', () => api)
const wrappers: VueWrapper[] = []
beforeEach(() => { vi.clearAllMocks(); api.listWorkflowVersions.mockImplementation(async (_id, page) => ({ items: [{ version: 7, kind: 'task', status: 'published', created_at: 'today', comment: '<img src=x onerror=alert(1)>' }], total: 21, page, pageSize: 20 })) })
afterEach(() => { wrappers.splice(0).forEach(w => w.unmount()) })
async function render() { const w = mount(Panel, { props: { workflowId: 'A', savedVersion: 8, dirty: true, active: true } }); wrappers.push(w); await flushPromises(); return w }
it('shows saved metadata, literal comments and real paging without preview or restoration actions', async () => {
 const w = await render(); expect(w.text()).toContain('已保存版本 v8'); expect(w.text()).toContain('草稿尚未保存'); expect(w.text()).toContain('<img src=x onerror=alert(1)>'); expect(w.find('img').exists()).toBe(false)
 expect(w.findAll('button').some(b => /预览|恢复/.test(b.text()))).toBe(false)
 await w.get('[data-testid="versions-next"]').trigger('click'); await flushPromises(); expect(w.text()).toContain('第 2 页'); expect(w.get('[data-testid="versions-next"]').attributes('disabled')).toBeDefined()
})
it('shows empty and explicit retry states while keeping errors private', async () => {
 api.listWorkflowVersions.mockResolvedValueOnce({ items: [], total: 0, page: 1, pageSize: 20 }); const w = await render(); expect(w.text()).toContain('暂无版本')
 api.listWorkflowVersions.mockRejectedValueOnce(new Error('DO_NOT_SHOW')); await w.vm.$.exposed!.refresh(); await flushPromises()
 expect(w.text()).toContain('请求失败'); expect(w.text()).not.toContain('DO_NOT_SHOW'); await w.get('[data-testid="versions-retry"]').trigger('click'); await flushPromises(); expect(w.text()).not.toContain('请求失败')
})
