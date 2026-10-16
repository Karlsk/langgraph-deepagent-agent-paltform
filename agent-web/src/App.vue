<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { bootstrap as bootstrapAuth } from '@/composables/useAuth'
import PlatformHeader from '@/components/layout/PlatformHeader.vue'
bootstrapAuth()
const route = useRoute()
const pageTitle = computed(() => String(route.meta.title ?? ''))
</script>

<template>
  <router-view v-if="route.meta.hideShell" />
  <div v-else class="app-shell">
    <PlatformHeader />
    <div v-if="route.meta.layout !== 'workflow'" class="app-crumb-bar">
      <el-breadcrumb separator="/"><el-breadcrumb-item :to="{ path: '/' }">首页</el-breadcrumb-item></el-breadcrumb>
      <strong class="app-crumb-bar__title">{{ pageTitle }}</strong>
    </div>
    <main class="app-main" :class="{ 'app-main--workflow': route.meta.layout === 'workflow' }"><router-view /></main>
  </div>
</template>

<style scoped>
.app-shell { display: flex; flex-direction: column; height: 100%; min-width: 0; min-height: 0; background: var(--color-bg-canvas); }
.app-crumb-bar { display: flex; align-items: center; gap: 12px; height: 48px; flex: 0 0 48px; padding: 0 24px; background: var(--color-bg-subtle); }
.app-crumb-bar__title { color: var(--color-text-primary); font-size: 14px; font-weight: 600; }
.app-main { flex: 1; min-height: 0; min-width: 0; padding: 24px; overflow-y: auto; }
.app-main--workflow { padding: 0; overflow: hidden; }
@media (max-width: 768px) { .app-main:not(.app-main--workflow) { padding: 16px; } }
</style>
