// @vitest-environment happy-dom
/**
 * WorkflowSecretsDialog 组件测试：env/provider 引用 CRUD、无明文字段、
 * 畸形引用拒绝静默丢弃、编辑改名 = 删除 + 新增。
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { Component } from 'vue'

import WorkflowSecretsDialog from '@/views/workflow/WorkflowSecretsDialog.vue'
import type { WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

const stubs = { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } }

async function mountOpened(secrets: WorkflowDefinitionV2DTO['secrets'] = {}) {
  const wrapper = mount(WorkflowSecretsDialog as Component, { props: { secrets }, global: { stubs } })
  ;(wrapper.vm as unknown as { open: () => void }).open()
  await wrapper.vm.$nextTick()
  return wrapper
}

describe('WorkflowSecretsDialog Secrets 弹窗', () => {
  it('新增 env 引用 → emit patch({ secrets }) 且界面无明文输入', async () => {
    const wrapper = await mountOpened()
    await wrapper.get('[data-testid="secret-add-button"]').trigger('click')
    await wrapper.get('[data-testid="secret-name"]').setValue('token')
    await wrapper.get('[data-testid="secret-ref"]').setValue('API_TOKEN')
    await wrapper.get('[data-testid="secret-form-confirm"]').trigger('click')
    expect(wrapper.emitted('patch')!.at(-1)![0]).toEqual({ token: { env: 'API_TOKEN' } })
    expect(wrapper.html()).not.toContain('plaintext')
    expect(wrapper.find('[data-testid="secret-value"]').exists()).toBe(false)
  })

  it('新增 provider 引用 → 二选一结构', async () => {
    const wrapper = await mountOpened()
    await wrapper.get('[data-testid="secret-add-button"]').trigger('click')
    await wrapper.get('[data-testid="secret-name"]').setValue('token')
    await wrapper.get('[data-testid="secret-source"]').setValue('provider')
    await wrapper.get('[data-testid="secret-ref"]').setValue('vault/token')
    await wrapper.get('[data-testid="secret-form-confirm"]').trigger('click')
    expect(wrapper.emitted('patch')!.at(-1)![0]).toEqual({ token: { provider: 'vault/token' } })
  })

  it('非法名称被拒绝并提示', async () => {
    const wrapper = await mountOpened()
    await wrapper.get('[data-testid="secret-add-button"]').trigger('click')
    await wrapper.get('[data-testid="secret-name"]').setValue('1-bad name')
    await wrapper.get('[data-testid="secret-ref"]').setValue('API_TOKEN')
    await wrapper.get('[data-testid="secret-form-confirm"]').trigger('click')
    expect(wrapper.emitted('patch')).toBeUndefined()
    expect(wrapper.get('[data-testid="secret-error"]').text()).not.toBe('')
  })

  it('编辑既有引用：回填表单，改名走删除+新增', async () => {
    const wrapper = await mountOpened({ token: { env: 'API_TOKEN' }, other: { provider: 'vault/other' } })
    expect(wrapper.get('[data-testid="secret-row-token"]').text()).toContain('env')
    expect(wrapper.get('[data-testid="secret-row-other"]').text()).toContain('provider')

    await wrapper.get('[data-testid="secret-edit-token"]').trigger('click')
    expect((wrapper.get('[data-testid="secret-name"]').element as HTMLInputElement).value).toBe('token')
    expect((wrapper.get('[data-testid="secret-ref"]').element as HTMLInputElement).value).toBe('API_TOKEN')
    await wrapper.get('[data-testid="secret-name"]').setValue('renamed')
    await wrapper.get('[data-testid="secret-source"]').setValue('provider')
    await wrapper.get('[data-testid="secret-ref"]').setValue('vault/token')
    await wrapper.get('[data-testid="secret-form-confirm"]').trigger('click')
    expect(wrapper.emitted('patch')!.at(-1)![0]).toEqual({
      renamed: { provider: 'vault/token' }, other: { provider: 'vault/other' },
    })
  })

  it('删除引用 → emit 不含该键的完整 map', async () => {
    const wrapper = await mountOpened({ token: { env: 'API_TOKEN' }, other: { provider: 'vault/other' } })
    await wrapper.get('[data-testid="secret-delete-token"]').trigger('click')
    expect(wrapper.emitted('patch')!.at(-1)![0]).toEqual({ other: { provider: 'vault/other' } })
  })

  it('既有引用畸形时拒绝新增/删除，不静默丢弃', async () => {
    const wrapper = await mountOpened({ broken: null } as unknown as WorkflowDefinitionV2DTO['secrets'])
    expect(wrapper.get('[data-testid="secret-row-broken"]').text()).toContain('无效引用')
    await wrapper.get('[data-testid="secret-add-button"]').trigger('click')
    await wrapper.get('[data-testid="secret-name"]').setValue('token')
    await wrapper.get('[data-testid="secret-ref"]').setValue('API_TOKEN')
    await wrapper.get('[data-testid="secret-form-confirm"]').trigger('click')
    expect(wrapper.emitted('patch')).toBeUndefined()
    expect(wrapper.get('[data-testid="secret-error"]').text()).toContain('无效')
  })

  it('空列表展示空态；readonly 隐藏增改入口', async () => {
    const wrapper = await mountOpened()
    expect(wrapper.find('[data-testid="secret-empty"]').exists()).toBe(true)
    const locked = mount(WorkflowSecretsDialog as Component, { props: { secrets: { token: { env: 'API_TOKEN' } }, readonly: true }, global: { stubs } })
    expect(locked.find('[data-testid="secret-add-button"]').exists()).toBe(false)
    expect(locked.find('[data-testid="secret-delete-token"]').exists()).toBe(false)
  })
})
