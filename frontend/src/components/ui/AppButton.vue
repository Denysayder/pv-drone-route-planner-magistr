<script setup lang="ts">
import AppIcon from "./AppIcon.vue";
withDefaults(
  defineProps<{
    icon?: string;
    variant?: string;
    type?: "button" | "submit" | "reset";
  }>(),
  { type: "button" },
);
</script>
<template>
  <button :type="type" class="btn" :class="variant">
    <AppIcon v-if="icon" :name="icon" /><slot />
  </button>
</template>
