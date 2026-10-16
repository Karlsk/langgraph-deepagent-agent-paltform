// @vitest-environment happy-dom
import { Window } from 'happy-dom'
/**
 * App 壳层顶栏测试：
 * - 右上角用户按钮为 el-dropdown：触发器为头像按钮，下拉内展示当前用户
 *   （用户名 / 邮箱）与「注销」项；
 * - 顶栏不再有独立的「注销」按钮（收纳进下拉）；
 * - 点击「注销」→ logout() + 成功提示 + 跳转 login。
 *
 * 零真实渲染：el-* 组件经 global.components 注册为受控 stub；
 * el-dropdown 系 stub 用 provide/inject 把 item 点击冒泡为 dropdown 的
 * command 事件（与 chat-view.spec.ts 同款模式）。
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { layoutComponents } from './fixtures/layout-components'
import { mount } from '@vue/test-utils'

import App from '@/App.vue'
import { installTheme } from '@/composables/useTheme'

const { logoutMock, notifySuccessMock, replaceMock } = vi.hoisted(() => ({
  logoutMock: vi.fn(),
  notifySuccessMock: vi.fn(),
  replaceMock: vi.fn(),
}))

const testUser = { id: 1, email: 'demo@example.com', username: 'demo' }
let currentUserValue: typeof testUser | null = testUser

vi.mock('@/composables/useAuth', () => ({
  bootstrap: vi.fn(),
  currentUser: () => currentUserValue,
  logout: (...args: unknown[]) => logoutMock(...args),
}))

vi.mock('@/utils/notify', () => ({
  notifySuccess: (...args: unknown[]) => notifySuccessMock(...args),
}))

const routeMock = { path: '/agent', fullPath: '/agent', meta: { title: 'Agent 管理' } }
vi.mock('vue-router', () => ({
  useRoute: () => routeMock,
  useRouter: () => ({ replace: (...args: unknown[]) => replaceMock(...args) }),
}))

function mountApp() {
  return mount(App, {
    global: {
      components: layoutComponents,
    },
  })
}

beforeEach(() => {
  vi.stubGlobal('localStorage', new Window({ url: 'http://localhost' }).localStorage)
  vi.clearAllMocks()
  currentUserValue = testUser
})

describe('App 壳层：右上角用户下拉', () => {
  it('头像为 el-dropdown 触发器；下拉内展示用户名与邮箱', () => {
    const wrapper = mountApp()

    const trigger = wrapper.find('button[aria-label="用户信息"]')
    expect(trigger.exists()).toBe(true)
    // 触发器包在 el-dropdown stub 内
    expect(trigger.element.parentElement?.classList.contains('el-dropdown-stub')).toBe(true)

    const menu = wrapper.find('.app-user .el-dropdown-menu-stub')
    expect(menu.exists()).toBe(true)
    expect(menu.text()).toContain('demo')
    expect(menu.text()).toContain('demo@example.com')
  })

  it('顶栏不再有独立「注销」按钮；注销项只存在于下拉内', () => {
    const wrapper = mountApp()

    const headerActions = wrapper.find('.app-header__actions')
    // 独立注销按钮（旧实现 aria-label="注销"）已移除
    expect(headerActions.find('button[aria-label="注销"]').exists()).toBe(false)

    const logoutItems = wrapper.findAll('button.el-dropdown-item-stub').filter((item) =>
      item.text().includes('注销'),
    )
    expect(logoutItems.length).toBe(1)
  })

  it('点击「注销」：调用 logout + 成功提示 + 跳转 login', async () => {
    const wrapper = mountApp()

    const logoutItem = wrapper
      .findAll('button.el-dropdown-item-stub')
      .find((item) => item.text().includes('注销'))
    expect(logoutItem).toBeDefined()

    await logoutItem!.trigger('click')
    await vi.waitFor(() => {
      expect(logoutMock).toHaveBeenCalledTimes(1)
      expect(notifySuccessMock).toHaveBeenCalledWith('已注销')
      expect(replaceMock).toHaveBeenCalledWith({ name: 'login' })
    })
  })

  it('未登录（currentUser 为 null）：下拉显示「未登录」且注销项禁用', () => {
    currentUserValue = null
    const wrapper = mountApp()

    const menu = wrapper.find('.app-user .el-dropdown-menu-stub')
    expect(menu.text()).toContain('未登录')

    const logoutItem = wrapper
      .findAll('button.el-dropdown-item-stub')
      .find((item) => item.text().includes('注销'))
    expect(logoutItem).toBeDefined()
    expect(logoutItem!.attributes('disabled')).toBeDefined()
  })
})

let disposeTheme: (() => void) | undefined
afterEach(() => { disposeTheme?.(); localStorage.removeItem('agent-web.theme'); vi.unstubAllGlobals() })
it('toggles the actual theme button and exposes the current dark state', async () => {
  localStorage.setItem('agent-web.theme', 'light')
  disposeTheme = installTheme()
  const wrapper = mountApp()
  const button = wrapper.get('button[aria-label="切换到深色主题"]')
  expect(button.attributes('aria-pressed')).toBe('false')
  await button.trigger('click')
  expect(button.attributes('aria-label')).toBe('切换到浅色主题')
  expect(button.attributes('aria-pressed')).toBe('true')
  expect(document.documentElement.dataset.theme).toBe('dark')
  const press = new MouseEvent('mousedown', { bubbles: true, cancelable: true })
  button.element.dispatchEvent(press)
  expect(press.defaultPrevented).toBe(true)
  wrapper.unmount()
})
