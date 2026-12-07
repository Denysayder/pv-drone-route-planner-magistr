<script setup lang="ts">
withDefaults(defineProps<{ plant?: string }>(), { plant: "" });
import AppIcon from "./AppIcon.vue";
</script>
<template>
  <RouterLink class="back" :to="plant ? { path: '/', query: { plant } } : '/'" data-action="overview"
    ><AppIcon name="back" /> ДО ОГЛЯДУ</RouterLink
  >
</template>
