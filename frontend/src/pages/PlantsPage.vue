<script setup lang="ts">
import {displayName} from '../locale';
import {ref,onMounted,onBeforeUnmount,watch} from 'vue';
import {useRoute,useRouter} from 'vue-router';
import {api,errorMessage,type Plant} from '../api/client';
import FlightTimePlanner from '../components/FlightTimePlanner.vue';
import AppButton from '../components/ui/AppButton.vue';
import {choosePlant,rememberPlant} from '../composables/usePlantSelection';
const route=useRoute(),router=useRouter(),plants=ref<Plant[]>([]),selected=ref(''),error=ref(''),loading=ref(true);let alive=true;
onBeforeUnmount(()=>{alive=false;});
onMounted(async()=>{try{const r=await api<Plant[]>('/plants');if(!alive)return;plants.value=r;selected.value=choosePlant(r,route.params.id);}catch(e){if(alive)error.value=errorMessage(e);}finally{if(alive)loading.value=false;}});
watch(()=>route.params.id,id=>{if(plants.value.some(p=>p.id===id))selected.value=String(id);});
function select(){rememberPlant(selected.value);router.replace(`/plants/${selected.value}`);}
</script>
<template><main class="main"><h1>Станції</h1><p v-if="loading" role="status">Завантаження… <span class="spinner"></span></p><p v-if="error" role="alert">{{error}} <button @click="$router.go(0)">Спробувати ще раз</button></p><template v-if="!loading&&selected"><label class="plant">Станція<select v-model="selected" aria-label="Станція" @change="select"><option v-for="p in plants" :key="p.id" :value="p.id">{{displayName(p.name)}}</option></select></label><p><AppButton @click="$router.push({path:'/',query:{plant:selected}})">АНАЛІЗИ</AppButton></p><FlightTimePlanner :key="selected" :plant-id="selected"/></template><p v-if="!loading&&!error&&!plants.length">Станції не налаштовано.</p></main></template>
