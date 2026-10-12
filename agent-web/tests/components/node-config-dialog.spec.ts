// @vitest-environment happy-dom
/**
 * NodeConfigDialog 组件测试：open 控制显隐、默认 slot 透传、closeBlocked 拒绝关闭。
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { Component } from 'vue'

import NodeConfigDialog from '@/views/workflow/NodeConfigDialog.vue'

const stubs = { ElDialog: {
  name: 'ElDialogStub',
  props: ['modelValue', 'title', 'showClose'],
  emits: ['update:modelValue'],
  template: '<div class="dialog-stub" :data-open="modelValue"><slot /><slot name="footer" /></div>',
} }

function mountDialog(props: Record<string, unknown> = {}) {
  return mount(NodeConfigDialog as Component, {
    props: { open: true, ...props },
    slots: { default: '<p data-testid="slot-content">panel body</p>' },
    global: { stubs },
  })
}

describe('NodeConfigDialog 节点配置弹窗', () => {
  it('open=true 渲染默认 slot 内容与关闭按钮', () => {
    const wrapper = mountDialog()
    expect(wrapper.get('[data-testid="slot-content"]').text()).toBe('panel body')
    expect(wrapper.get('[data-testid="node-config-close"]').text()).toBe('关闭')
  })

  it('点击关闭 emit request-close', async () => {
    const wrapper = mountDialog()
    await wrapper.get('[data-testid="node-config-close"]').trigger('click')
    expect(wrapper.emitted('request-close')).toHaveLength(1)
  })

  it('closeBlocked=true：关闭禁用并展示提示，el-dialog 关闭请求被拦截', async () => {
    const wrapper = mountDialog({ closeBlocked: true, closeHint: '请先修正草稿' })
    expect(wrapper.get('[data-testid="node-config-close"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[role="alert"]').text()).toBe('请先修正草稿')
    await wrapper.get('[data-testid="node-config-close"]').trigger('click')
    expect(wrapper.emitted('request-close')).toBeUndefined()
    wrapper.getComponent({ name: 'ElDialogStub' }).vm.$emit('update:modelValue', false)
    expect(wrapper.emitted('request-close')).toBeUndefined()
  })

  it('closeBlocked=false 时 el-dialog 的关闭请求透传为 request-close', async () => {
    const wrapper = mountDialog()
    wrapper.getComponent({ name: 'ElDialogStub' }).vm.$emit('update:modelValue', false)
    expect(wrapper.emitted('request-close')).toHaveLength(1)
    wrapper.getComponent({ name: 'ElDialogStub' }).vm.$emit('update:modelValue', true)
    expect(wrapper.emitted('request-close')).toHaveLength(1)
  })
})
