import { describe, expect, it, vi } from 'vitest'

/**
 * useAuth 模块单例 mock：守卫依赖 hasUserToken() 返回值；
 * 让每个用例显式注入登录态，避免模块副作用污染。
 *
 * Phase 1 G1：路由守卫以 ``hasUserToken()``（access_token）为准。
 */
const hasUserTokenMock = vi.fn()
vi.mock('@/composables/useAuth', () => ({
  hasUserToken: () => hasUserTokenMock(),
}))

vi.mock('vue-router', async (importOriginal) => {
  const router = await importOriginal<typeof import('vue-router')>()
  return { ...router, createWebHistory: router.createMemoryHistory }
})

import router from '@/router'

describe('控制台导航路由', () => {
  it('暴露登录页与业务导航页面（含 workflow 列表 / 设计器）', () => {
    const routes = router
      .getRoutes()
      .filter((route) => route.name !== undefined)
      .map((route) => ({ name: route.name, path: route.path }))
      .sort((left, right) => String(left.name).localeCompare(String(right.name)))

    expect(routes).toEqual([
      { name: 'agent', path: '/agent' },
      { name: 'agentapp', path: '/agentapp' },
      { name: 'bundle', path: '/bundle' },
      { name: 'chat', path: '/chat' },
      { name: 'chatSession', path: '/chat/:sessionId' },
      { name: 'llm', path: '/llm' },
      { name: 'llm-trash', path: '/llm/trash' },
      { name: 'login', path: '/login' },
      { name: 'mcp', path: '/mcp' },
      { name: 'permission-groups', path: '/settings/permission-groups' },
      { name: 'register', path: '/register' },
      { name: 'skill', path: '/skill' },
      { name: 'subagent', path: '/subagent' },
      { name: 'workflow', path: '/workflow' },
      { name: 'workflow-api', path: '/workflow/:workflowId/api' },
      { name: 'workflow-design', path: '/workflow/:workflowId/design' },
      { name: 'workflow-logs', path: '/workflow/:workflowId/logs' },
      { name: 'workflow-monitoring', path: '/workflow/:workflowId/monitoring' },
      { name: 'workflow-new-design', path: '/workflow/new/design' },
    ])
  })

  it('回收站路由 /llm/trash 挂载 ProviderTrashList 且受认证守卫保护', { timeout: 15_000 }, async () => {
    hasUserTokenMock.mockReturnValue(false)
    await router.push('/llm/trash')
    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/llm/trash')

    hasUserTokenMock.mockReturnValue(true)
    await router.push('/llm/trash')
    expect(router.currentRoute.value.name).toBe('llm-trash')
    expect(router.currentRoute.value.meta.title).toBe('提供商回收站')
  })
  it('工作流设计器路由 /workflow/:workflowId/design 受认证守卫保护', { timeout: 15_000 }, async () => {
    hasUserTokenMock.mockReturnValue(false)
    await router.push('/workflow/demo/design')
    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/workflow/demo/design')

    hasUserTokenMock.mockReturnValue(true)
    await router.push('/workflow/demo/design')
    expect(router.currentRoute.value.name).toBe('workflow-design')
    expect(router.currentRoute.value.meta.title).toBe('编辑工作流')
  })

  it('新建工作流设计器 /workflow/new/design 匹配 new 路由而非 :workflowId 参数', { timeout: 15_000 }, async () => {
    hasUserTokenMock.mockReturnValue(true)
    await router.push('/workflow/new/design')
    expect(router.currentRoute.value.name).toBe('workflow-new-design')
    expect(router.currentRoute.value.meta.title).toBe('新建工作流')
  })

  it('运行日志路由 /workflow/:workflowId/logs 受认证守卫保护', { timeout: 15_000 }, async () => {
    hasUserTokenMock.mockReturnValue(false)
    await router.push('/workflow/demo/logs')
    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/workflow/demo/logs')

    hasUserTokenMock.mockReturnValue(true)
    await router.push('/workflow/demo/logs')
    expect(router.currentRoute.value.name).toBe('workflow-logs')
    expect(router.currentRoute.value.meta.title).toBe('运行日志')
    expect(router.currentRoute.value.params.workflowId).toBe('demo')
  })

  it('运行监测路由 /workflow/:workflowId/monitoring 受认证守卫保护', { timeout: 15_000 }, async () => {
    hasUserTokenMock.mockReturnValue(false)
    await router.push('/workflow/demo/monitoring')
    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/workflow/demo/monitoring')

    hasUserTokenMock.mockReturnValue(true)
    await router.push('/workflow/demo/monitoring')
    expect(router.currentRoute.value.name).toBe('workflow-monitoring')
    expect(router.currentRoute.value.meta.title).toBe('运行监测')
    expect(router.currentRoute.value.params.workflowId).toBe('demo')
  })
})

describe('认证路由守卫', () => {
  it('未登录访问受保护路由（/llm） → 重定向到 /login 并携带 redirect 参数', async () => {
    hasUserTokenMock.mockReturnValue(false)
    await router.push('/llm')
    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/llm')
  })

  it('未登录访问 /login → 正常放行（不走重定向）', async () => {
    hasUserTokenMock.mockReturnValue(false)
    await router.push({ name: 'login' })
    expect(router.currentRoute.value.name).toBe('login')
  })

  it('已登录访问 /login → 重定向到 redirect 或默认 /llm', async () => {
    hasUserTokenMock.mockReturnValue(true)
    await router.push({ name: 'login', query: { redirect: '/agent' } })
    expect(router.currentRoute.value.path).toBe('/agent')

    await router.push({ name: 'login' })
    expect(router.currentRoute.value.path).toBe('/llm')
  })

  it('已登录访问受保护路由 → 正常放行', async () => {
    hasUserTokenMock.mockReturnValue(true)
    await router.push({ name: 'agent' })
    expect(router.currentRoute.value.name).toBe('agent')
  })

  it('未登录访问 /register → 正常放行（不走重定向）', async () => {
    hasUserTokenMock.mockReturnValue(false)
    await router.push({ name: 'register' })
    expect(router.currentRoute.value.name).toBe('register')
  })

  it('已登录访问 /register?redirect=/agent → 重定向到 /agent', async () => {
    hasUserTokenMock.mockReturnValue(true)
    await router.push({ name: 'register', query: { redirect: '/agent' } })
    expect(router.currentRoute.value.name).toBe('agent')
  })

  it('已登录访问 /register → 重定向到默认 /llm', async () => {
    hasUserTokenMock.mockReturnValue(true)
    await router.push({ name: 'register' })
    expect(router.currentRoute.value.name).toBe('llm')
  })
})

describe('workflow layout keeps authentication and route identity', () => {
  it.each([
    ['/workflow/new/design', 'design'], ['/workflow/demo/design', 'design'],
    ['/workflow/demo/api', 'api'], ['/workflow/demo/logs', 'logs'], ['/workflow/demo/monitoring', 'monitoring'],
  ])('%s uses workflow layout without making the route public', async (path, section) => {
    hasUserTokenMock.mockReturnValue(false)
    await router.push(path + '?origin=shell#panel')
    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe(path + '?origin=shell#panel')
    hasUserTokenMock.mockReturnValue(true)
    await router.push(path + '?origin=shell#panel')
    expect(router.currentRoute.value.meta.layout).toBe('workflow')
    expect(router.currentRoute.value.meta.workflowSection).toBe(section)
    expect(router.currentRoute.value.meta.hideShell).not.toBe(true)
  })
  it('only the existing two authentication pages hide the shell', () => {
    expect(router.getRoutes().filter(r => r.meta.hideShell).map(r => r.name).sort()).toEqual(['login', 'register'])
  })
})
