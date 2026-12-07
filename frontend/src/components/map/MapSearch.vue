<script setup lang="ts">
import { onMounted, ref } from "vue";
import AppIcon from "../ui/AppIcon.vue";
const emit = defineEmits<{ close: [] }>();
const input = ref<HTMLInputElement>();
const query = ref("");
onMounted(() => input.value?.focus());
const results = [
  [
    "Ruta C-431, Tierra Amarilla, Provincia de Copiapó, регіон Атакама, Чилі",
    "дорога — без класифікації",
  ],
  [
    "Fatih Eczanesi, Mum Baba Caddesi, Sivas, Örtülüpınar Mahallesi, Sivas Belediyesi, Sivas, Центральна Анатолія, 58040, Туреччина",
    "об’єкт — аптека",
  ],
  [
    "Mariahout, Laarbeek, Північний Брабант, Нідерланди, 5738 RH, Нідерланди",
    "дорога — будівництво",
  ],
  ["Hacılar, Lalapaşa, Edirne, Мармуровоморський регіон, Туреччина", "населений пункт — село"],
  [
    "1, Kriekampen, Oirschot, Північний Брабант, Нідерланди, 5688 PS, Нідерланди",
    "місце — будинок",
  ],
];
</script>
<template>
  <div class="map-search" @keydown.esc.prevent.stop="emit('close')">
    <div class="search-input">
      <AppIcon name="search" /><input
        id="map-search-input"
        ref="input"
        v-model="query"
        placeholder="Знайти місце…"
        aria-label="Знайти місце"
      /><button type="button" aria-label="Закрити пошук" @click="emit('close')">
        ×
      </button>
    </div>
    <button
      v-for="result in results"
      :key="result[0]"
      type="button"
      class="result"
      @click="emit('close')"
    >
      {{ result[0] }} <i>{{ result[1] }}</i>
    </button>
    <footer>Демонстраційні результати · © учасники OpenStreetMap</footer>
  </div>
</template>
