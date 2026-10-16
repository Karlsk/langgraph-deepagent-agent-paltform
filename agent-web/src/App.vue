<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { bootstrap as bootstrapAuth } from '@/composables/useAuth'
import PlatformHeader from '@/components/layout/PlatformHeader.vue'
import WorkflowAppShell from '@/views/workflow/WorkflowAppShell.vue'
import { provideWorkflowAppIdentity, type WorkflowAppSection } from '@/composables/useWorkflowAppIdentity'
bootstrapAuth()
const route = useRoute()
const { identity } = provideWorkflowAppIdentity(route)
const isWorkflow = computed(() => route.meta.layout === 'workflow')
const section = computed(() => route.meta.workflowSection as WorkflowAppSection)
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
    <WorkflowAppShell v-if="isWorkflow" :identity="identity" :active="section" :is-new="route.name === 'workflow-new-design'"><router-view /></WorkflowAppShell>
    <main v-else class="app-main"><router-view /></main>
  </div>
</template>

<style scoped>
.app-shell { display: flex; flex-direction: column; height: 100%; min-width: 0; min-height: 0; background: var(--color-bg-canvas); }
.app-crumb-bar { display: flex; align-items: center; gap: 12px; height: 48px; flex: 0 0 48px; padding: 0 24px; background: var(--color-bg-subtle); }
.app-crumb-bar__title { color: var(--color-text-primary); font-size: 14px; font-weight: 600; }
.app-main { flex: 1; min-height: 0; min-width: 0; padding: 24px; overflow-y: auto; }
@media (max-width: 768px) { .app-main { padding: 16px; } }
</style>
