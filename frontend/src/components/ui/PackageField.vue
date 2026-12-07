<script setup lang="ts">
import {displayName} from '../../locale';
import { computed, nextTick, ref } from 'vue';
import { useDismiss } from '../../composables/useDismiss';
const props = defineProps<{ id: string; options: {id: string; title: string}[]; error?: string }>();
const model = defineModel<string[]>({ required: true });
const root = ref<HTMLElement>(), field = ref<HTMLElement>();
const open = ref(false);
const selected = computed(() => props.options.filter(option => model.value.includes(option.id)));
function close() { open.value = false; }
function escape(event: KeyboardEvent) {
  if (!open.value) return;
  event.preventDefault(); event.stopPropagation(); close(); field.value?.focus();
}
async function menuFocus() {
  open.value = true; await nextTick();
  root.value?.querySelector<HTMLButtonElement>('.package-menu button')?.focus();
}
function choose(id: string) {
  if (!model.value.includes(id)) model.value = [...model.value, id];
  close(); field.value?.focus();
}
function remove(id: string) { model.value = model.value.filter(value => value !== id); field.value?.focus(); }
function navigate(event: KeyboardEvent) {
  if (!['ArrowDown','ArrowUp','Home','End'].includes(event.key)) return;
  event.preventDefault();
  const buttons = [...(root.value?.querySelectorAll<HTMLButtonElement>('.package-menu button') || [])];
  const current = buttons.indexOf(document.activeElement as HTMLButtonElement);
  const index = event.key === 'Home' ? 0 : event.key === 'End' ? buttons.length - 1 : (current + (event.key === 'ArrowDown' ? 1 : -1) + buttons.length) % buttons.length;
  buttons[index]?.focus();
}
useDismiss(root, close, () => open.value, () => field.value?.focus());
defineExpose({ focus: () => field.value?.focus() });
</script>
<template>
  <div ref="root" class="package" @keydown.esc="escape">
    <div :id="id" ref="field" class="field package-field" role="button" tabindex="0"
      aria-label="Пакети послуг" aria-haspopup="listbox" :aria-expanded="open" :aria-controls="`${id}-options`"
      :aria-invalid="!!error" :aria-describedby="error ? `${id}-error` : undefined" data-action="package"
      @click="open = !open" @keydown.enter.self.prevent="open = !open" @keydown.space.self.prevent="open = !open" @keydown.down.self.prevent="menuFocus">
      <span class="package-values"><span v-for="option in selected" :key="option.id" class="pill">{{displayName(option.title)}}<button type="button" aria-label="Видалити пакет послуг" :title="`Видалити ${option.title}`" @click.stop="remove(option.id)">×</button></span></span>
      <span class="chevron">{{open ? '▲' : '▼'}}</span>
    </div>
    <div v-if="open" :id="`${id}-options`" class="package-menu" role="listbox" aria-label="Доступні пакети послуг" aria-multiselectable="true" @keydown="navigate">
      <button v-for="option in options" :key="option.id" type="button" role="option" :aria-selected="model.includes(option.id)" data-action="select-package" @click="choose(option.id)">{{displayName(option.title)}}</button>
      <p v-if="!options.length" class="catalog-empty">Для цієї станції немає доступних пакетів послуг.</p>
    </div>
    <p v-if="error" :id="`${id}-error`" class="field-error" role="alert">{{error}}</p>
  </div>
</template>
