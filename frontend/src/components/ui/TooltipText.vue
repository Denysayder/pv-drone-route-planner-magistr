<script setup lang="ts">
defineProps<{ text: string }>();
</script>
<template>
  <span class="tooltip-anchor" tabindex="0"
    ><slot /><span class="tooltip" role="tooltip">{{ text }}</span></span
  >
</template>
