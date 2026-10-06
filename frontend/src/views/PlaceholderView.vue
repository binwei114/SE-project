<script setup lang="ts">
defineProps<{ title: string; description: string }>()
</script>

<template>
  <section>
    <h1>{{ title }}</h1>
    <p class="description">{{ description }}</p>
    <RouterLink to="/test/hello">查看前端 demo</RouterLink>
  </section>
</template>
