<script setup lang="ts">
import {displayName} from '../locale';
import { ref, reactive, watch, nextTick, onBeforeUnmount } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { api, errorMessage, type Plant, type Analysis, type AnalysisPage } from '../api/client';
import {auth} from '../composables/useAuth';
import BackLink from '../components/ui/BackLink.vue';
import AppButton from '../components/ui/AppButton.vue';
import DateField from '../components/ui/DateField.vue';
import TooltipText from '../components/ui/TooltipText.vue';
import { rememberPlant } from '../composables/usePlantSelection';
const route = useRoute(), router = useRouter();
const plant = ref<Plant>(), date = ref(''), drone = ref(''), error = ref('');
const auto = ref(false), uncertain = ref(false);
let knownIds = new Set<string>(), dispatched = false;
let latestCreated = 0, submittedBody: {acquisition_date:string;drone_profile_id:string;auto_campaign:boolean}|undefined;
const busy = ref(false), loading = ref(true), valid = ref(false);
const dateField = ref<InstanceType<typeof DateField>>(), droneField = ref<HTMLSelectElement>();
const errors = reactive({date:'', drone:''});
let revision = 0, alive = true;
onBeforeUnmount(() => {alive = false; revision++;});
async function initialize() {
  const current = ++revision; loading.value = true; valid.value = false; error.value = ''; plant.value = undefined;
  date.value = ''; drone.value = ''; uncertain.value = false;
  try {
    const plants = await api<Plant[]>('/plants'); if (current !== revision || !alive) return;
    plant.value = plants.find(p => p.id === route.query.plant);
    if (!plant.value) {error.value = 'Перш ніж створити аналіз, виберіть станцію на сторінці огляду.'; return;}
    rememberPlant(plant.value.id);
    drone.value = plant.value.default_drone_id || (plant.value.drones.length === 1 ? plant.value.drones[0].id : '');
    valid.value = true;
  } catch(e) {if (current === revision && alive) error.value = errorMessage(e);}
  finally {if (current === revision && alive) loading.value = false;}
}
watch(() => route.query.plant, initialize, {immediate:true});
async function submit() {
  if (busy.value || uncertain.value || !valid.value || !plant.value) return;
  const submitRevision = revision, plantId = plant.value.id;
  errors.date = date.value ? '' : 'Виберіть дату знімання.';
  errors.drone = drone.value ? '' : 'Виберіть дрон.';
  await nextTick();
  if (!alive || revision !== submitRevision) return;
  if (errors.date) {dateField.value?.focus(); return;}
  if (errors.drone) {droneField.value?.focus(); return;}
  if (busy.value || uncertain.value) return;
  const body = {acquisition_date:date.value, drone_profile_id:drone.value, auto_campaign:auto.value};
  busy.value = true; error.value = '';
  try {
    dispatched = false;
    const before = await api<AnalysisPage>(`/plants/${plantId}/analyses?page_size=100`);
    if (!alive || revision !== submitRevision) return;
    knownIds = new Set(before.results.map(a=>a.id));
    latestCreated = Math.max(0, ...before.results.map(a=>Date.parse(a.created_at)));
    submittedBody = body;
    dispatched = true;
    const analysis = await api<Analysis & {auto_campaign_error?:string}>(`/plants/${plantId}/analyses`, 'POST', submittedBody);
    if (alive && revision === submitRevision) await router.push({path:`/analyses/${analysis.id}/flights`,query:analysis.auto_campaign_error?{auto_error:analysis.auto_campaign_error}:{}});
  } catch(e) {
    if (!alive || revision !== submitRevision) return;
    error.value = errorMessage(e);
    if (dispatched && (!(e as {status?:number})?.status || (e as {status:number}).status >= 500)) {uncertain.value = true; await recover();}
  } finally {busy.value = false;}
}
async function recover() {
  if (!plant.value || !submittedBody) return;
  const current = revision;
  busy.value = true;
  try {
    const data = await api<AnalysisPage>(`/plants/${plant.value.id}/analyses?page_size=100`);
    if (!alive || revision !== current) return;
    const matching = data.results.filter(a => !knownIds.has(a.id) && a.owner === auth.user?.id && Date.parse(a.created_at) >= latestCreated && a.acquisition_date === submittedBody!.acquisition_date && a.drone_snapshot.id === submittedBody!.drone_profile_id);
    if (matching.length === 1) {await router.replace(`/analyses/${matching[0].id}/flights`); return;}
    error.value = 'Відповідь на запит створення перервано. Дані форми збережено. Перевірте збережені аналізи, перш ніж надсилати нове завдання.';
  } catch(e) {if(alive && revision === current) error.value = 'Не вдалося перевірити збереження аналізу. Дані форми збережено. Повторіть перевірку після відновлення з’єднання.';}
  finally {busy.value = false;}
}
</script>
<template>
  <main class="main"><BackLink :plant="plant?.id"/><div class="form-heading"><h1>Новий аналіз</h1><p class="subtitle">{{displayName(plant?.name || '')}}</p></div>
    <p v-if="loading" role="status">Завантаження… <span class="spinner"></span></p>
    <p v-if="error" role="alert">{{error}} <button v-if="!valid" @click="initialize">Спробувати ще раз</button></p>
    <p v-if="uncertain"><button :disabled="busy" @click="recover">Перевірити збереження аналізу</button> <RouterLink :to="{path:'/',query:{plant:plant?.id}}">Огляд аналізів</RouterLink></p>
    <form v-if="valid" novalidate @submit.prevent="submit"><fieldset class="campaign-fields new-analysis-fields" :disabled="busy" :inert="busy">
      <div class="form-row"><label for="acquisition-date">Дата знімання</label><DateField id="acquisition-date" ref="dateField" v-model="date" label="Дата знімання" :error="date ? '' : errors.date"/></div>
      <template v-if="date">
        <div class="form-row"><label for="drone">Дрон</label><div><select id="drone" ref="droneField" v-model="drone" :aria-invalid="!!errors.drone && !drone"><option value="" disabled>{{plant?.drones.length ? 'Виберіть дрон' : 'Для цієї станції немає доступних дронів'}}</option><option v-for="d in plant?.drones" :key="d.id" :value="d.id">{{displayName(d.title)}}</option></select><p v-if="errors.drone && !drone" class="field-error" role="alert">{{errors.drone}}</p></div></div>
        <div class="check-row"><label><input id="auto-campaign" v-model="auto" type="checkbox">Автоматично створити польотну кампанію</label><TooltipText text="Для розрахунку польотної кампанії використовуйте підготовлені ділянки польотів і типові налаштування профілю."><span class="help">?</span></TooltipText></div>
      </template>
      <div class="form-actions"><AppButton type="submit" variant="outline" data-action="create-analysis" :disabled="busy || uncertain"><span v-if="busy" class="spinner"></span>СТВОРИТИ АНАЛІЗ</AppButton></div>
    </fieldset></form>
  </main>
</template>
