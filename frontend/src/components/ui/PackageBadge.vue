<script setup lang="ts">
import { computed } from 'vue';
import {displayName} from '../../locale';
const props = defineProps<{ title: string }>();
// Split only a suffix actually present in the catalog title; never invent a tier.
const parts = computed(() => displayName(props.title).match(/^(.*?)(\s+\d+K\s*-?\s*.*)$/));
</script>
<template><span class="badge">{{parts ? parts[1] : displayName(title)}}<em v-if="parts">{{parts[2].trim().replace(/\s+-\s+/, ' ')}}</em></span></template>
