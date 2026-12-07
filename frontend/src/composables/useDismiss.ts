import { onMounted, onBeforeUnmount, type Ref } from "vue";
export function useDismiss(
  root: Ref<HTMLElement | undefined>,
  close: () => void,
  isOpen?: () => boolean,
  restoreFocus?: () => void,
) {
  const click = (event: MouseEvent) => {
    if (root.value && !root.value.contains(event.target as Node)) close();
  };
  const key = (event: KeyboardEvent) => {
    if (event.key !== "Escape" || event.defaultPrevented || !isOpen?.()) return;
    event.preventDefault();
    close();
    restoreFocus?.();
  };
  onMounted(() => {
    document.addEventListener("click", click);
    document.addEventListener("keydown", key);
  });
  onBeforeUnmount(() => {
    document.removeEventListener("click", click);
    document.removeEventListener("keydown", key);
  });
}
