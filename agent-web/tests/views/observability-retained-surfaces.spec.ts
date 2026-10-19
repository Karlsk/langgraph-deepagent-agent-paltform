import { expect, it, vi } from 'vitest'
const auth = vi.hoisted(() => ({ token: false }))
vi.mock('@/composables/useAuth', () => ({ hasUserToken: () => auth.token }))
vi.mock('vue-router', async original => { const real = await original<typeof import('vue-router')>(); return { ...real, createWebHistory: real.createMemoryHistory } })
import router from '@/router'
it.each([['/bundle', 'bundle'], ['/settings/permission-groups', 'permission-groups'], ['/llm/trash', 'llm-trash']])('preserves the authenticated entry for %s', async (path, name) => {
 auth.token = false; await router.push(path)
 expect(router.currentRoute.value.name).toBe('login'); expect(router.currentRoute.value.query.redirect).toBe(path)
 auth.token = true; await router.push(path)
 expect(router.currentRoute.value.name).toBe(name)
})
