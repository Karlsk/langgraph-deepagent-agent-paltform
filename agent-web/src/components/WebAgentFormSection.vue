<script setup lang="ts">
import { useId } from 'vue'

defineProps<{ title: string; description?: string }>()
const titleId = useId()
</script>

<template>
  <section class="app-form-section" :aria-labelledby="titleId">
    <h3 :id="titleId" class="app-form-section__title">{{ title }}</h3>
    <p v-if="description" class="app-form-help">{{ description }}</p>
    <slot />
  </section>
</template>
