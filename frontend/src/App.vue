<script setup lang="ts">
import AppShell from './components/AppShell.vue';
import { auth } from './composables/useAuth';
</script>
<template>
  <AppShell v-if="auth.status === 'authenticated'"><RouterView :key="auth.generation" /></AppShell>
  <main v-else-if="auth.status === 'unknown' && !auth.error" class="main"><p>Перевірка сеансу…</p></main>
  <RouterView v-else :key="auth.generation" />
</template>
