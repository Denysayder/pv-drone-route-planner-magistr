<script setup lang="ts">
import AppIcon from "../ui/AppIcon.vue";
defineProps<{ icon: string; label: string }>();
</script>
<template>
  <button
    type="button"
    class="map-btn tooltip-anchor"
    :aria-label="label"
    :title="label"
  >
    <AppIcon :name="icon" /><span class="tooltip">{{ label }}</span>
  </button>
</template>
