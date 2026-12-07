<script setup lang="ts">
import {displayName} from '../locale';
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { api, errorMessage, type Plant, type Analysis, type AnalysisPage } from '../api/client';
import AppButton from '../components/ui/AppButton.vue';
import { choosePlant, rememberPlant } from '../composables/usePlantSelection';
const route = useRoute(), router = useRouter();
const plants = ref<Plant[]>([]), plant = ref(''), rows = ref<Analysis[]>([]);
const error = ref(''), count = ref(0), page = ref(1), pageSize = ref(10), busy = ref(true), now = ref(Date.now());
const lastPage = computed(() => Math.max(1, Math.ceil(count.value / pageSize.value)));
const labels: Record<string,string> = {EMPTY:'Порожньо', UPLOADING:'Завантаження даних', DATA_COMPLETE:'Дані зібрано', VERIFIED:'Повноту даних перевірено', PROCESSING:'Обробка', FINISHED:'Завершено'};
let revision = 0, alive = true;
const timer = setInterval(() => now.value = Date.now(), 10000);
onBeforeUnmount(() => { alive = false; revision++; clearInterval(timer); });
function relativeTime(timestamp: string) {
  const seconds = Math.max(0, Math.floor((now.value - Date.parse(timestamp)) / 1000));
  const [value, unit] = seconds < 60 ? [seconds,'second'] : seconds < 3600 ? [Math.floor(seconds/60),'minute'] : seconds < 86400 ? [Math.floor(seconds/3600),'hour'] : [Math.floor(seconds/86400),'day'];
  return new Intl.RelativeTimeFormat('uk-UA', {numeric:'auto'}).format(-Number(value), unit as Intl.RelativeTimeFormatUnit);
}
async function load() {
  if (!plant.value) return;
  const current = ++revision; busy.value = true; error.value = '';
  try {
    const data = await api<AnalysisPage>(`/plants/${plant.value}/analyses?page=${page.value}&page_size=${pageSize.value}`);
    if (current !== revision || !alive) return;
    rows.value = data.results; count.value = data.count;
  } catch(e) { if (current === revision && alive) error.value = errorMessage(e); }
  finally { if (current === revision && alive) busy.value = false; }
}
async function selectPlant() {
  rememberPlant(plant.value);
  rows.value = []; count.value = 0; page.value = 1;
  await router.replace({path:'/', query:{plant:plant.value}}); await load();
}
async function resizePage() { pageSize.value = Math.min(100, Math.max(1, Math.trunc(Number(pageSize.value)) || 10)); page.value = 1; await load(); }
function go(value: number) { page.value = value; void load(); }
function createOrOpen() {
  if (busy.value || error.value) return;
  void router.push({path:'/analyses/new',query:{plant:plant.value}});
}
async function initialize() {
  busy.value = true; error.value = '';
  try {
    const data = await api<Plant[]>('/plants'); if (!alive) return;
    plants.value = data;
    plant.value = choosePlant(data, route.query.plant);
    if (plant.value) await load(); else busy.value = false;
  } catch(e) { if (alive) { error.value = errorMessage(e); busy.value = false; } }
}
onMounted(initialize);
watch(() => route.query.plant, id => { if (typeof id === 'string' && id !== plant.value && plants.value.some(p => p.id === id)) { plant.value = id; void selectPlant(); } });
</script>
<template>
  <main class="main overview">
    <div class="registry-heading"><div class="registry-title"><h1>Огляд аналізів</h1><p class="subtitle">Керуйте всіма своїми аналізами.</p></div>
    <div class="overview-actions">
      <AppButton :disabled="busy || !plant || !!error" data-action="new-analysis" @click="createOrOpen">СТВОРИТИ АНАЛІЗ</AppButton>
      <label class="plant">Станція<select v-model="plant" aria-label="Станція" @change="selectPlant"><option v-for="item in plants" :key="item.id" :value="item.id">{{displayName(item.name)}}</option></select></label>
    </div>
    </div>
    <div class="table-wrap"><table class="overview-table" :aria-busy="busy"><thead><tr><th>Назва</th><th>Дата знімання</th><th>Стан</th><th class="analysis-actions" aria-label="Дії"></th></tr></thead><tbody>
      <tr v-if="busy"><td colspan="4" class="empty" role="status">Завантаження… <span class="spinner"></span></td></tr>
      <tr v-else-if="error"><td colspan="4" class="empty"><span role="alert">{{error}}</span> <button @click="plants.length ? load() : initialize()">Спробувати ще раз</button></td></tr>
      <template v-else><tr v-for="row in rows" :key="row.id" class="hover-row">
        <td><RouterLink :to="`/analyses/${row.id}/flights`">{{row.name}}</RouterLink><span class="subtext">{{row.author}}</span></td>
        <td>{{row.acquisition_date}}</td>
        <td>{{labels[row.lifecycle_state] || 'Невідомо'}} <span v-if="row.lifecycle_state === 'FINISHED'" class="green">✓</span><span class="subtext" :title="row.updated_at">{{relativeTime(row.updated_at)}}</span></td>
        <td><AppButton variant="outline square row-action" aria-label="Відкрити аналіз" @click="$router.push(`/analyses/${row.id}/flights`)">›</AppButton></td>
      </tr><tr v-if="!rows.length"><td colspan="4" class="empty">{{plants.length ? 'Немає даних' : 'Станції не налаштовано.'}}</td></tr></template>
    </tbody></table></div>
    <div class="pager"><label>На сторінці<input v-model.number="pageSize" aria-label="На сторінці" type="number" min="1" max="100" :disabled="busy" @change="resizePage"></label>
      <div class="pages"><button aria-label="Перша сторінка" :disabled="busy || page === 1" @click="go(1)">«</button><button aria-label="Попередня сторінка" :disabled="busy || page === 1" @click="go(page-1)">‹</button><button class="selected" aria-current="page">{{page}}</button><button aria-label="Наступна сторінка" :disabled="busy || page >= lastPage" @click="go(page+1)">›</button><button aria-label="Остання сторінка" :disabled="busy || page >= lastPage" @click="go(lastPage)">»</button></div><span>Усього: {{count}}</span>
    </div>
  </main>
</template>
