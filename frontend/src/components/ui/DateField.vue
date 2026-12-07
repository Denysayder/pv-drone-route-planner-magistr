<script setup lang="ts">
import { computed, nextTick, ref } from "vue";
import AppIcon from "./AppIcon.vue";
import { useDismiss } from "../../composables/useDismiss";

const props = defineProps<{ label: string; error?: string; id: string; disabled?: boolean }>();
const model = defineModel<string>({ required: true });
const root = ref<HTMLElement>();
const field = ref<HTMLButtonElement>();
const open = ref(false);
const iso = (date: Date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
const initialDate = () => iso(new Date());
const month = ref(new Date(`${model.value || initialDate()}T12:00:00`));
const title = computed(() => month.value.toLocaleDateString("uk-UA", { month: "long", year: "numeric" }));
const days = computed(() => {
  const first = new Date(month.value.getFullYear(), month.value.getMonth(), 1, 12);
  const offset = (first.getDay() + 6) % 7;
  const count = Math.ceil((offset + new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate()) / 7) * 7;
  return Array.from({ length: count }, (_, index) => new Date(first.getFullYear(), first.getMonth(), index - offset + 1, 12));
});
function changeMonth(delta: number) {
  month.value = new Date(month.value.getFullYear(), month.value.getMonth() + delta, 1, 12);
}
function resetMonth() { month.value = new Date(`${model.value || initialDate()}T12:00:00`); }
function dismiss() { open.value = false; field.value?.focus(); }

useDismiss(root, () => {
  open.value = false;
}, () => open.value, () => field.value?.focus());
defineExpose({ focus: () => field.value?.focus() });
async function toggle() {
  open.value = !open.value;
  if (open.value) {
    resetMonth();
    await nextTick();
    root.value?.querySelector<HTMLButtonElement>(`[data-date="${model.value || initialDate()}"]`)?.focus();
  }
}
function choose(day: Date) {
  model.value = iso(day);
  dismiss();
}
async function navigate(event: KeyboardEvent, day: Date) {
  const delta: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 };
  if (event.key in delta) {
    event.preventDefault();
    const next = new Date(day.getFullYear(), day.getMonth(), day.getDate() + delta[event.key], 12);
    month.value = next;
    await nextTick();
    root.value?.querySelector<HTMLButtonElement>(`[data-date="${iso(next)}"]`)?.focus();
  }
}
</script>
<template>
  <div ref="root" class="date-wrap" @keydown.esc="open && ($event.preventDefault(), $event.stopPropagation(), dismiss())">
    <button
      :id="id"
      ref="field"
      type="button"
      class="field date-field"
      data-action="calendar"
      :aria-label="label"
      :aria-expanded="open"
      :aria-invalid="!!error"
      :aria-describedby="error ? `${id}-error` : undefined"
      :disabled="disabled"
      @click="toggle"
    >
      <AppIcon name="calendar" /><span>{{ model || "YYYY-MM-DD" }}</span>
    </button>
    <p v-if="error" :id="`${id}-error`" class="field-error" role="alert">
      {{ error }}
    </p>
    <div
      v-if="open"
      class="calendar"
      role="dialog"
      :aria-label="`Виберіть ${label.toLowerCase()}`"
    >
      <div class="cal-status">{{ model || "Дату не вибрано" }}</div>
      <div class="cal-controls">
        <button type="button" aria-label="Попередній рік" @click="changeMonth(-12)">«</button>
        <button type="button" aria-label="Попередній місяць" @click="changeMonth(-1)">‹</button>
        <button type="button" aria-label="Показати вибраний місяць" @click="resetMonth">●</button>
        <button type="button" aria-label="Наступний місяць" @click="changeMonth(1)">›</button>
        <button type="button" aria-label="Наступний рік" @click="changeMonth(12)">»</button>
      </div>
      <div class="cal-title">{{ title }}</div>
      <div class="cal-grid">
        <span v-for="day in ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Нд']" :key="day">{{ day }}</span>
        <button v-for="day in days" :key="iso(day)" type="button"
          :data-day="day.getMonth() === month.getMonth() ? day.getDate() : undefined"
          :data-date="iso(day)"
          :aria-label="iso(day)" :aria-pressed="model === iso(day)"
          :class="{ today: iso(day) === initialDate(), outside: day.getMonth() !== month.getMonth(), chosen: model === iso(day) }"
          @click="choose(day)" @keydown="navigate($event, day)">{{ day.getDate() }}</button>
      </div>
      <div class="cal-footer">Використовуйте клавіші зі стрілками для вибору дати</div>
    </div>
  </div>
</template>
