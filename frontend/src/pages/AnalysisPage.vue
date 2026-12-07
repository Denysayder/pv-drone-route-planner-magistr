<script setup lang="ts">
import {displayName} from '../locale';
import { ref, watch, onBeforeUnmount, nextTick } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { api, ApiError, errorMessage, type Analysis } from '../api/client';
import CampaignList from '../components/CampaignList.vue';
import BackLink from '../components/ui/BackLink.vue';
import AppIcon from '../components/ui/AppIcon.vue';
import DateField from '../components/ui/DateField.vue';
import AppButton from '../components/ui/AppButton.vue';
import { rememberPlant } from '../composables/usePlantSelection';
const route = useRoute(), router = useRouter(), analysis = ref<Analysis|null>(null), error = ref(''), name = ref(''), date = ref(''), busy = ref(false), loading = ref(true), saved = ref(false);
const tabs = [{label:'Редагувати', icon:'edit', key:'edit'}, {label:'Польоти', icon:'case', key:'flights'}];
let revision = 0, alive = true;
onBeforeUnmount(() => {alive = false; revision++;});
async function load() {
  const current = ++revision; analysis.value = null; error.value = ''; loading.value = true; saved.value = false;
  try {
    const data = await api<Analysis>(`/analyses/${route.params.id}`);
    if (current !== revision || !alive) return;
    if (['upload','download'].includes(String(route.params.tab))) {await router.replace({path:`/analyses/${data.id}/flights`,query:route.query}); if(!alive) return;}
    analysis.value = data; rememberPlant(data.plant); name.value = data.name; date.value = data.acquisition_date;
  } catch(e) {if (current === revision && alive) error.value = e instanceof ApiError && e.status === 404 ? 'Аналіз не знайдено.' : errorMessage(e);}
  finally {if (current === revision && alive) loading.value = false;}
}
watch(() => route.params.id, load, {immediate:true});
watch(() => route.params.tab, tab => {if (['upload','download'].includes(String(tab))) void load();});
async function save() {
  if (busy.value || !analysis.value) return;
  busy.value = true; error.value = ''; saved.value = false;
  const id = analysis.value.id;
  try {
    const data = await api<Analysis>(`/analyses/${id}`, 'PATCH', {name:name.value, acquisition_date:date.value});
    if (alive && analysis.value?.id === id) {analysis.value = data; name.value = data.name; saved.value = true;}
  } catch(e) {if (alive && analysis.value?.id === id) error.value = errorMessage(e);}
  finally {busy.value = false;}
}
async function activate(key: string) { if (analysis.value) await router.push(`/analyses/${analysis.value.id}/${key}`); }
async function tabKey(event: KeyboardEvent) {
  if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
  event.preventDefault();
  const keys = ['edit','flights']; const index = keys.indexOf(String(route.params.tab));
  const target = event.key === 'Home' ? 0 : event.key === 'End' ? 1 : (index + (event.key === 'ArrowRight' ? 1 : -1) + 2) % 2;
  await activate(keys[target]); await nextTick(); document.getElementById(`tab-${keys[target]}`)?.focus();
}
</script>
<template>
  <main class="main analysis"><BackLink :plant="analysis?.plant"/>
    <p v-if="loading" role="status">Завантаження… <span class="spinner"></span></p>
    <p v-if="error" role="alert">{{error}} <button v-if="!analysis" @click="load">Спробувати ще раз</button></p>
    <template v-if="analysis">
      <div class="analysis-passport"><h1>{{displayName(analysis.name)}}</h1>
      <div class="tabs" role="tablist" aria-label="Розділи аналізу" @keydown="tabKey">
        <button v-for="tab in tabs" :id="`tab-${tab.key}`" :key="tab.key" role="tab" :data-tab="tab.label" :aria-selected="route.params.tab === tab.key" :tabindex="route.params.tab === tab.key ? 0 : -1" :aria-controls="`panel-${tab.key}`" :class="{current:route.params.tab === tab.key}" @click="activate(tab.key)"><AppIcon :name="tab.icon"/>{{tab.label}}</button>
      </div>
      </div>
      <section :id="`panel-${route.params.tab}`" role="tabpanel" :aria-labelledby="`tab-${route.params.tab}`">
        <form v-if="route.params.tab === 'edit'" @submit.prevent="save"><fieldset class="campaign-fields" :disabled="busy"><div class="form-row"><label for="name">Назва</label><input id="name" v-model="name" maxlength="180" required></div><div class="form-row"><label for="edit-date">Дата знімання</label><DateField id="edit-date" v-model="date" label="Дата знімання"/></div><AppButton type="submit" :disabled="busy">ЗБЕРЕГТИ</AppButton></fieldset><p v-if="saved" role="status">Зміни збережено.</p></form>
        <CampaignList v-else-if="route.params.tab === 'flights'" :key="analysis.id" :analysis="analysis"/>
      </section>
    </template>
  </main>
</template>
