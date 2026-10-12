// @vitest-environment happy-dom
/**
 * DslImportDialog 组件测试：合法 JSON → emit import；空/非法 → 错误态且不 emit。
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { Component } from 'vue'

import DslImportDialog from '@/views/workflow/DslImportDialog.vue'

const stubs = { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } }

async function mountOpened() {
  const wrapper = mount(DslImportDialog as Component, { global: { stubs } })
  ;(wrapper.vm as unknown as { open: () => void }).open()
  await wrapper.vm.$nextTick()
  return wrapper
}

describe('DslImportDialog 导入 DSL 弹窗', () => {
  it('合法 JSON → emit import(text) 并清空草稿', async () => {
    const wrapper = await mountOpened()
    await wrapper.get('[data-testid="dsl-import-text"]').setValue('{"schema_version": 2}')
    await wrapper.get('[data-testid="dsl-import-confirm"]').trigger('click')
    expect(wrapper.emitted('import')).toEqual([['{"schema_version": 2}']])
    expect((wrapper.get('[data-testid="dsl-import-text"]').element as HTMLTextAreaElement).value).toBe('')
  })

  it('非法 JSON → 错误态、不 emit、弹窗保留', async () => {
    const wrapper = await mountOpened()
    await wrapper.get('[data-testid="dsl-import-text"]').setValue('{bad json')
    await wrapper.get('[data-testid="dsl-import-confirm"]').trigger('click')
    expect(wrapper.emitted('import')).toBeUndefined()
    expect(wrapper.get('[data-testid="dsl-import-error"]').text()).toContain('JSON')
  })

  it('空文本 → 提示且不 emit', async () => {
    const wrapper = await mountOpened()
    await wrapper.get('[data-testid="dsl-import-confirm"]').trigger('click')
    expect(wrapper.emitted('import')).toBeUndefined()
    expect(wrapper.get('[data-testid="dsl-import-error"]').text()).not.toBe('')
  })
})
