<script setup lang="ts">
import { nextTick, onMounted, onBeforeUnmount, ref } from "vue";
defineProps<{ label: string; variant?: string }>();
const emit = defineEmits<{ close: [] }>();
const root = ref<HTMLElement>();
let previous: HTMLElement | null = null;
function onKey(event: KeyboardEvent) {
  if (event.key === "Escape" && !event.defaultPrevented) {
    event.preventDefault();
    emit("close");
  }
  if (event.key !== "Tab") return;
  const scope = root.value?.querySelector<HTMLElement>('[data-focus-scope="true"]') || root.value;
  const focusable = [
    ...(scope?.querySelectorAll<HTMLElement>(
      'button:not(:disabled),a[href],input:not(:disabled),select:not(:disabled),[tabindex="0"]',
    ) || []),
  ].filter((el) => el.getClientRects().length);
  const first = focusable[0],
    last = focusable.at(-1);
  if (!scope?.contains(document.activeElement) || document.activeElement === root.value) {
    event.preventDefault();
    (event.shiftKey ? last : first)?.focus();
  } else if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last?.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first?.focus();
  }
}
onMounted(async () => {
  previous = document.activeElement as HTMLElement;
  document.body.classList.add("modal-open");
  await nextTick();
  root.value?.focus({ preventScroll: true });
  document.addEventListener("keydown", onKey);
});
onBeforeUnmount(() => {
  document.body.classList.remove("modal-open");
  document.removeEventListener("keydown", onKey);
  previous?.isConnected && previous.focus({ preventScroll: true });
});
</script>
<template>
  <Teleport to="body"
    ><div class="scrim" :class="variant">
      <section
        ref="root"
        :class="variant === 'viewer-scrim' ? 'viewer' : 'modal'"
        role="dialog"
        aria-modal="true"
        :aria-label="label"
        tabindex="-1"
      >
        <slot />
      </section></div
  ></Teleport>
</template>
