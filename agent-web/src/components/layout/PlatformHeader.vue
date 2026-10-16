<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowDown, FullScreen, Moon, Sunny, SwitchButton, User } from '@element-plus/icons-vue'
import type { DropdownInstance } from 'element-plus'
import { currentUser, logout as logoutAction } from '@/composables/useAuth'
import { useTheme } from '@/composables/useTheme'
import { notifySuccess } from '@/utils/notify'
import { platformNavigation } from './platformNavigation'
const route = useRoute()
const router = useRouter()
const user = currentUser()
const { isDark, toggleTheme } = useTheme()
const menus = ref<DropdownInstance[]>([])
const compactMenu = ref<DropdownInstance>()
function isCurrent(path: string): boolean { return route.path === path || (path === '/chat' && route.path.startsWith('/chat/')) || (path === '/workflow' && route.path.startsWith('/workflow/')) }
function closeNavigationMenus(): void { menus.value.forEach(menu => menu.handleClose?.()); compactMenu.value?.handleClose?.() }
function navigate(command: string, _instance: unknown, event?: MouseEvent | KeyboardEvent): void {
  if (event && (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || ('button' in event && event.button !== 0))) return
  void router.push(command)
}
async function toggleFullscreen(): Promise<void> {
  if (document.fullscreenElement) {
    await document.exitFullscreen()
  } else {
    await document.documentElement.requestFullscreen()
  }
}

async function handleLogout(): Promise<void> {
  logoutAction()
  notifySuccess('已注销')
  await router.replace({ name: 'login' })
}

/** 用户下拉 command 分发（EP dropdown 惯例：command 机制而非直接 click） */
function handleUserCommand(command: string): void {
  if (command === 'logout') {
    void handleLogout()
  }
}
</script>

<template>
  <header class="app-header">
    <router-link class="app-brand" to="/chat" aria-label="Agent Web 首页"><span class="app-brand__mark" aria-hidden="true">A</span><strong>Agent Web</strong></router-link>
    <slot name="navigation-toggle" />
    <nav class="platform-nav" aria-label="平台导航">
      <template v-for="group in platformNavigation" :key="group.label">
        <router-link v-if="group.items.length === 1" class="platform-nav__link" :to="group.items[0]!.path" :aria-current="isCurrent(group.items[0]!.path) ? 'page' : undefined">{{ group.label }}</router-link>
        <el-dropdown v-else ref="menus" trigger="click" @command="navigate">
          <button class="platform-nav__group" :class="{ 'is-active': group.items.some(item => isCurrent(item.path)) }" type="button">{{ group.label }} <el-icon><ArrowDown /></el-icon></button>
          <template #dropdown><el-dropdown-menu><el-dropdown-item v-for="item in group.items" :key="item.path" :command="item.path"><router-link class="platform-nav__destination" :to="item.path" :aria-current="isCurrent(item.path) ? 'page' : undefined" @click="closeNavigationMenus">{{ item.label }}</router-link></el-dropdown-item></el-dropdown-menu></template>
        </el-dropdown>
      </template>
    </nav>
    <el-dropdown ref="compactMenu" class="platform-nav-compact" trigger="click" @command="navigate">
      <button class="platform-nav__group" type="button">平台导航 <el-icon><ArrowDown /></el-icon></button>
      <template #dropdown><el-dropdown-menu data-testid="platform-compact-menu"><template v-for="group in platformNavigation" :key="group.label"><el-dropdown-item v-for="item in group.items" :key="item.path" :command="item.path"><router-link class="platform-nav__destination" :to="item.path" :aria-current="isCurrent(item.path) ? 'page' : undefined" @click="closeNavigationMenus">{{ item.label }}</router-link></el-dropdown-item></template></el-dropdown-menu></template>
    </el-dropdown>
        <div class="app-header__actions">
          <button
            class="app-header__icon-btn"
            type="button"
            aria-label="全屏"
            @click="toggleFullscreen"
          >
            <el-icon><FullScreen /></el-icon>
          </button>
          <button
            class="app-header__icon-btn"
            type="button"
            :aria-label="isDark ? '切换到浅色主题' : '切换到深色主题'"
            :aria-pressed="isDark"
            @mousedown.prevent
            @click="toggleTheme"
          >
            <el-icon><Sunny v-if="isDark" /><Moon v-else /></el-icon>
          </button>
          <el-dropdown class="app-user" trigger="click" @command="handleUserCommand">
            <button class="app-header__icon-btn" type="button" aria-label="用户信息">
              <el-avatar :size="28" class="app-user__avatar">
                <el-icon><User /></el-icon>
              </el-avatar>
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <div class="app-user__meta" :title="user?.email">
                  <span class="app-user__meta-name">
                    {{ user ? (user.username ?? user.email) : '未登录' }}
                  </span>
                  <span v-if="user" class="app-user__meta-email">{{ user.email }}</span>
                </div>
                <el-dropdown-item divided :disabled="!user" command="logout">
                  <el-icon><SwitchButton /></el-icon>
                  注销
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
  </header>
</template>
<style scoped>
.app-header { box-sizing: border-box; display: flex; align-items: center; gap: 20px; height: 56px; flex: 0 0 56px; padding: 0 20px; border-bottom: 1px solid var(--color-border-default); background: var(--color-bg-surface); }
.app-brand { display: flex; align-items: center; gap: 8px; color: var(--color-text-primary); text-decoration: none; flex-shrink: 0; }
.app-brand__mark { display: grid; place-items: center; width: 30px; height: 30px; border-radius: var(--radius-md); background: var(--color-primary-500); color: var(--color-text-on-solid); font-weight: 700; }
.app-brand strong { font-family: var(--app-font-display); font-size: 15px; }
.platform-nav { display: flex; align-items: center; gap: 16px; min-width: 0; }
.platform-nav__link, .platform-nav__group { padding: 6px 8px; color: var(--color-text-secondary); text-decoration: none; font-size: 13px; white-space: nowrap; }
.platform-nav__group { display: inline-flex; align-items: center; gap: 6px; border: 0; background: transparent; }
.platform-nav__link[aria-current], .platform-nav__group.is-active, .platform-nav__destination[aria-current] { color: var(--color-primary-500); font-weight: 600; }
.platform-nav__destination { display: block; color: inherit; text-decoration: none; width: 100%; }
.platform-nav-compact { display: none; }
.app-header__actions { margin-left: auto; flex-shrink: 0; }
.app-header__actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.app-header__icon-btn {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border: none;
  border-radius: 50%;
  background: var(--color-bg-subtle);
  color: var(--color-text-secondary);
  cursor: pointer;
  font-size: 15px;
  transition:
    background var(--duration-base) var(--ease-standard),
    color var(--duration-base) var(--ease-standard);
}

.app-header__icon-btn:hover {
  background: var(--color-primary-50);
  color: var(--color-primary-500);
}

.app-user__avatar {
  background: var(--color-primary-50);
  color: var(--color-primary-500);
}

/* 下拉内用户信息块：不可点击、hover 不变色，仅展示身份 */
.app-user__meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 180px;
  padding: 10px 16px 8px;
  cursor: default;
}

.app-user__meta-name {
  color: var(--color-text-primary);
  font-size: 14px;
  font-weight: 600;
  line-height: 1.3;
}

.app-user__meta-email {
  color: var(--color-text-tertiary);
  font-size: 12px;
  line-height: 1.3;
  word-break: break-all;
}

@media (max-width: 1023px) { .platform-nav { display: none; } .platform-nav-compact { display: inline-flex; } .app-header { gap: 10px; padding: 0 12px; } }
@media (max-width: 480px) { .app-brand strong { display: none; } .app-header { gap: 6px; padding: 0 8px; } .app-header__actions { gap: 4px; } }
</style>
