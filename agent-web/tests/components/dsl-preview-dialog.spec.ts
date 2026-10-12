// @vitest-environment happy-dom
/**
 * DslPreviewDialog 组件测试：pre 内容、复制失败降级、下载触发 <a download>。
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import type { Component } from 'vue'

import DslPreviewDialog from '@/views/workflow/DslPreviewDialog.vue'

const stubs = { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } }
const JSON_TEXT = '{"schema_version": 2, "workflow_id": "rich"}'

function mountDialog() {
  return mount(DslPreviewDialog as Component, { props: { json: JSON_TEXT, filename: 'rich.json' }, global: { stubs } })
}

describe('DslPreviewDialog DSL 预览弹窗', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('open 后渲染 workflow-preview pre 展示 JSON 文本', async () => {
    const wrapper = mountDialog()
    ;(wrapper.vm as unknown as { open: () => void }).open()
    await wrapper.vm.$nextTick()
    expect(wrapper.get('[data-testid="workflow-preview"]').text()).toContain('"workflow_id": "rich"')
  })

  it('复制成功调用 clipboard.writeText', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', { clipboard: { writeText } })
    const wrapper = mountDialog()
    ;(wrapper.vm as unknown as { open: () => void }).open()
    await wrapper.vm.$nextTick()
    await wrapper.get('[data-testid="dsl-copy-button"]').trigger('click')
    expect(writeText).toHaveBeenCalledWith(JSON_TEXT)
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('复制失败展示降级提示', async () => {
    const writeText = vi.fn().mockRejectedValue(new Error('denied'))
    vi.stubGlobal('navigator', { clipboard: { writeText } })
    const wrapper = mountDialog()
    ;(wrapper.vm as unknown as { open: () => void }).open()
    await wrapper.vm.$nextTick()
    await wrapper.get('[data-testid="dsl-copy-button"]').trigger('click')
    await wrapper.vm.$nextTick()
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
  })

  it('下载生成 Blob 并用带 download 属性的 <a> 触发', async () => {
    const createObjectURL = vi.fn().mockReturnValue('blob:preview')
    const revokeObjectURL = vi.fn()
    vi.stubGlobal('URL', { createObjectURL, revokeObjectURL })
    const click = vi.fn()
    const anchorFactory = vi.fn().mockImplementation(() => ({ href: '', download: '', click }))
    const originalCreate = document.createElement.bind(document)
    vi.spyOn(document, 'createElement').mockImplementation(((tag: string, options?: ElementCreationOptions) =>
      tag === 'a' ? anchorFactory() as unknown as HTMLAnchorElement : originalCreate(tag, options)) as typeof document.createElement)
    const wrapper = mountDialog()
    ;(wrapper.vm as unknown as { open: () => void }).open()
    await wrapper.vm.$nextTick()
    await wrapper.get('[data-testid="dsl-download-button"]').trigger('click')
    expect(createObjectURL).toHaveBeenCalledTimes(1)
    expect(click).toHaveBeenCalledTimes(1)
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:preview')
  })
})
