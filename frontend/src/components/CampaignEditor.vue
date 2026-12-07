<script setup lang="ts">
import {displayName} from '../locale';
import {ref,watch,onBeforeUnmount,onMounted,computed} from 'vue';
import {api,ApiError,errorMessage,type Analysis,type Plant,type FlightSettings as Settings} from '../api/client';
import {emptyGeometry,type Geometry,type Campaign,type Metrics} from '../api/campaigns';
import {auth} from '../composables/useAuth';
import AppDialog from './ui/AppDialog.vue';
import AppButton from './ui/AppButton.vue';
import DateField from './ui/DateField.vue';
import GeoMap from './map/GeoMap.vue';
const reason=(e:unknown)=>e instanceof ApiError?e.message:errorMessage(e);
const props=defineProps<{analysis:Analysis;campaign?:Campaign;nextNumber?:number}>();
const emit=defineEmits<{close:[];saved:[campaign:Campaign]}>();
const geometry=ref<Geometry>(emptyGeometry()),name=ref(displayName(props.campaign?.name||`Польотна кампанія ${props.nextNumber||1}`)),date=ref(props.campaign?.start_date||props.analysis.acquisition_date),hotswap=ref(true);
const version=ref(0),plantVersion=ref(0),center=ref<number[]|null>(null),provenance=ref(''),timezone=ref(''),large=ref(false),busy=ref(false),loaded=ref(false),sketch=ref(false),error=ref(''),notice=ref('');
const metrics=ref<Metrics>(),validationError=ref(''),preview=ref<Geometry>(),map=ref<InstanceType<typeof GeoMap>>();
const catalog=ref<Plant>(),fileInput=ref<HTMLInputElement>(),original=ref(''),drawnReason=ref(false);
const drone=ref(props.campaign?.input_snapshot.profiles?.drone.id||props.analysis.drone_snapshot.id);
const selectedDrone=computed(()=>catalog.value?.drones.find(d=>d.id===drone.value));
const flightSettings=ref<Settings>();
watch(selectedDrone,d=>{
 const defaults=d?.camera?.planning_defaults;
 flightSettings.value=defaults?JSON.parse(JSON.stringify(props.campaign?.input_snapshot.profiles?.drone.id===d.id&&props.campaign.input_snapshot.flight_settings||defaults)):undefined;
});
const planningIssues=computed(()=>{
 if(!catalog.value)return [];
 const issues:string[]=[];
 const selectedDrone=catalog.value.drones.find(d=>d.id===drone.value);
 if(!selectedDrone?.planning_enabled||!selectedDrone.camera)issues.push('Для вибраного дрона відсутні параметри камери для розрахунку маршруту.');
 if(!selectedDrone?.camera?.planning_defaults&&!props.analysis.package_snapshots.some(p=>p.requirements?.terrain==='flat_assumption'))issues.push('Виберіть дрон із налаштованим профілем знімання.');
 return issues;
});
const dirty=computed(()=>loaded.value&&JSON.stringify(geometry.value)!==original.value);
const directionRequired=ref(false);
const windowsOpen=ref(false);
const windowPolicy=ref(props.campaign?.input_snapshot.window_policy||'manual');
const manualWindows=ref<{starts_at:string;ends_at:string}[]>(JSON.parse(JSON.stringify(props.campaign?.input_snapshot.manual_windows||[])));
const windowError=ref('');
const windowSummary=computed(()=>windowPolicy.value==='weather_forecast_v1'?'Інтервали польотів: за щоденним прогнозом погоди.':manualWindows.value.length?`Інтервали польотів: ${manualWindows.value.length} власних інтервалів. Доступні лише зазначені дати й час.`:'Інтервали польотів: щодня з 09:00 до 17:00 протягом 14 днів від дати початку.');
function addWindow(){
 let day=date.value;
 if(manualWindows.value.length){
  const last=manualWindows.value.at(-1)!.starts_at.slice(0,10);
  const next=new Date(last+'T12:00:00Z');
  if(!Number.isNaN(next.getTime())){next.setUTCDate(next.getUTCDate()+1);day=next.toISOString().slice(0,10);}
 }
 manualWindows.value.push({starts_at:day+'T09:00:00',ends_at:day+'T17:00:00'});
}
watch([manualWindows,windowPolicy,date],()=>windowError.value='',{deep:true});

watch(geometry,()=>{if(directionRequired.value&&geometry.value.flight_areas.every(a=>a.purpose!=='survey'||a.selected_edge)){error.value='';directionRequired.value=false;}},{deep:true});
const key=crypto.randomUUID();let submittedBody:unknown;let timer:ReturnType<typeof setTimeout>;let validationAbort:AbortController|undefined;let alive=true;
async function loadTemplate(){const t=await api<{version:number;geometry:Geometry;center:number[]|null;provenance:string;timezone:string;source?:string;campaign_name?:string}>(`/plants/${props.analysis.plant}/template?analysis=${props.analysis.id}`);version.value=t.version;plantVersion.value=t.version;geometry.value=t.geometry;center.value=t.center;provenance.value=t.provenance;timezone.value=t.timezone;}
onMounted(async()=>{try{
 catalog.value=(await api<Plant[]>(`/plants?analysis=${props.analysis.id}`)).find(p=>p.id===props.analysis.plant);
 if(catalog.value){
  if(!catalog.value.drones.some(d=>d.id===drone.value)||(!props.campaign&&!selectedDrone.value?.planning_enabled))drone.value=catalog.value.default_drone_id||catalog.value.drones[0]?.id||'';
 }
 await loadTemplate();if(props.campaign){geometry.value=JSON.parse(JSON.stringify(props.campaign.input_snapshot.geometry));version.value=props.campaign.input_snapshot.template_version;hotswap.value=props.campaign.input_snapshot.battery_hotswap;}original.value=JSON.stringify(geometry.value);loaded.value=true;
}catch(e){error.value=reason(e);}});
watch(geometry,()=>{clearTimeout(timer);validationAbort?.abort();metrics.value=undefined;validationError.value='';timer=setTimeout(async()=>{const request=new AbortController();validationAbort=request;try{const r=await api<{metrics:Metrics}>('/geometry/validate','POST',geometry.value,{signal:request.signal});if(!request.signal.aborted&&alive){metrics.value=r.metrics;validationError.value='';}}catch(e){if(!request.signal.aborted&&alive)validationError.value=reason(e);}},250);},{deep:true});
onBeforeUnmount(()=>{alive=false;clearTimeout(timer);validationAbort?.abort();});
function body(){return {name:name.value,start_date:date.value,geometry:geometry.value,template_version:version.value,battery_hotswap:hotswap.value,drone_profile_id:drone.value,...(flightSettings.value?{flight_settings:flightSettings.value}:{}),...(windowPolicy.value==='weather_forecast_v1'?{window_policy:windowPolicy.value}:manualWindows.value.length?{manual_windows:manualWindows.value}:{}),...(props.campaign?{expected_revision:props.campaign.revision}:{})};}
async function save(){
 if(busy.value)return;
 if(planningIssues.value.length){error.value=planningIssues.value.join(' ');return;}
 if(sketch.value){error.value='Завершіть або скасуйте малювання полігона перед збереженням.';return;}
 busy.value=true;error.value='';windowError.value='';directionRequired.value=false;
 try{
  let saved:Campaign;
  if(props.campaign){saved=await api<Campaign>(`/analyses/${props.analysis.id}/campaigns/${props.campaign.id}`,'PUT',body());}
  else{submittedBody ||= JSON.parse(JSON.stringify(body()));saved=await api<Campaign>(`/analyses/${props.analysis.id}/campaigns`,'POST',submittedBody,{headers:{'Idempotency-Key':key}});}
  if(alive)emit('saved',saved);
 }catch(e){
  if(e instanceof ApiError&&e.code==='INVALID_WINDOW'){windowError.value=reason(e);windowsOpen.value=true;}
  else error.value=reason(e);
  if(e instanceof ApiError&&e.code==='DIRECTION_REQUIRED'){directionRequired.value=true;map.value?.selectDirection();}
  if((e as any)?.status && (e as any).status<500)submittedBody=undefined;
 }finally{busy.value=false;}
}
async function savePlant(){busy.value=true;error.value='';try{const r=await api<{version:number}>(`/plants/${props.analysis.plant}/template`,'PUT',{expected_version:plantVersion.value,geometry:geometry.value});version.value=r.version;plantVersion.value=r.version;original.value=JSON.stringify(geometry.value);notice.value='Шаблон станції збережено.';}catch(e){error.value=reason(e);}finally{busy.value=false;}}
async function importFile(event:Event){const input=event.target as HTMLInputElement,file=input.files?.[0];if(!file)return;preview.value=undefined;error.value='';try{if(!file.name.toLowerCase().endsWith('.kml'))throw new Error('Використовуйте полігони у файлі .kml. Формат KMZ не підтримується.');if(file.size>512*1024)throw new Error('Максимальний розмір KML — 512 КіБ.');const r=await api<{geometry:Geometry}>(`/analyses/${props.analysis.id}/kml-preview`,'POST',{filename:file.name,text:await file.text()});preview.value=r.geometry;}catch(e){error.value=e instanceof Error?e.message:errorMessage(e);}finally{input.value='';}}
function confirmImport(){if(!preview.value)return;geometry.value.flight_areas.push(...preview.value.flight_areas);preview.value=undefined;map.value?.abort();setTimeout(()=>map.value?.fit(),0);}
function close(){if(busy.value)return;if(large.value){large.value=false;return;}emit('close');}
</script>
<template>
<AppDialog variant="campaign-scrim" :label="campaign?'Редагувати польотну кампанію':'Створити польотну кампанію'" @close="close">
 <button class="close" aria-label="Закрити польотну кампанію" :disabled="busy" @click="close">×</button>
 <h2>{{campaign?'Редагувати польотну кампанію':'Створити польотну кампанію'}}</h2>
 <form @submit.prevent="save"><fieldset class="campaign-fields campaign-workspace" :disabled="busy||!loaded">
 <div class="campaign-map-workspace"> <GeoMap v-if="loaded" ref="map" v-model="geometry" :center="center" :plant-name="catalog?.name" :large="large" :total-area="metrics?.gross_area_m2" :area-metrics="metrics?.areas" :can-save="auth.user?.role==='ADMIN'&&dirty&&!sketch&&!validationError" :busy="busy" :preview-open="!!preview" @cancel-import="preview=undefined" @expand="large=!large" @sketch="sketch=$event" @save-plant="savePlant" @import-kml="fileInput?.click()">
  <div v-if="preview" class="import-preview" role="dialog" aria-label="Попередній перегляд KML"><strong>Попередній перегляд імпорту: {{preview.flight_areas.length}} полігонів</strong><p v-for="a in preview.flight_areas" :key="a.id">{{displayName(a.name)}} · {{a.vertices.length}} вершин</p><button type="button" @click="confirmImport">Підтвердити імпорт до чернетки</button><button type="button" @click="preview=undefined">Скасувати імпорт</button></div>
  <p v-if="error||validationError||notice" class="map-feedback" :role="error||validationError?'alert':'status'">{{error||validationError||notice}} <button type="button" aria-label="Закрити повідомлення" @click="error='';notice=''">×</button></p>
 </GeoMap>
 </div>
 <div class="campaign-parameters">
 <div class="group"><label class="field-label" for="campaign-name">Назва</label><input id="campaign-name" v-model="name" required maxlength="180"></div>
 <div class="two-col group"><div><label class="field-label" for="campaign-drone">Дрон</label><select id="campaign-drone" v-model="drone" required><option v-for="d in catalog?.drones" :key="d.id" :value="d.id">{{displayName(d.title)}}</option></select></div>
 <div class="campaign-date"><label class="field-label" for="campaign-start">Дата початку</label><DateField id="campaign-start" v-model="date" label="Дата початку"/><button type="button" class="windows-action" @click="windowsOpen=true">Інтервали польотів</button></div></div>

 <div v-if="windowsOpen" class="window-settings" role="region" aria-label="Інтервали польотів" @keydown.esc.stop="windowsOpen=false">
 <label class="field-label" for="window-policy">Інтервали польотів · {{timezone}}</label><select id="window-policy" v-model="windowPolicy"><option value="manual">Вручну / типові налаштування профілю</option><option value="weather_forecast_v1">Щоденний прогноз погоди</option></select>
 <template v-if="windowPolicy==='manual'"><p class="subtext">Введіть дату й час у часовому поясі {{timezone}}; зміщення від UTC застосовується автоматично. Початок і кінець мають бути в межах одного дня. Якщо інтервали не задано, польоти доступні щодня з 09:00 до 17:00 протягом 14 днів від дати початку.</p><p v-if="manualWindows.length" class="subtext">Власні інтервали замінюють типовий щоденний розклад. Додайте кожен доступний день. Знімання кожного полігона має повністю вкладатися в один інтервал; поділіть великі полігони на менші ділянки.</p><div v-for="(w,i) in manualWindows" :key="i" class="manual-window"><label>Початок<input v-model="w.starts_at" placeholder="YYYY-MM-DDTHH:mm" required></label><label>Кінець<input v-model="w.ends_at" placeholder="YYYY-MM-DDTHH:mm" required></label><button type="button" :aria-label="`Видалити інтервал ${i+1}`" @click="manualWindows.splice(i,1)">×</button></div><button type="button" @click="addWindow">Додати інтервал</button></template>
 <p v-else class="subtext">Використовувати актуальні інтервали щоденного прогнозу цієї станції з <RouterLink :to="`/plants/${analysis.plant}`" target="_blank">Планувальник часу польотів</RouterLink>. Налаштування панелей і прогноз зберігаються разом із польотною кампанією. Місячна оцінка за ясного неба показує сезонні можливості.</p>
 <p v-if="windowError" class="field-error" role="alert">{{windowError}}</p>
 <button type="button" @click="windowsOpen=false">Готово</button></div>
 <p class="subtext">{{windowSummary}} Часовий пояс: {{timezone}}.</p>
 <label class="switch" title="Планування за цифровим двійником для цієї станції не налаштовано."><input type="checkbox" checked aria-label="Використовувати намальовані ділянки польотів" @click.prevent="drawnReason=!drawnReason">Використовувати намальовані ділянки польотів <span class="help" tabindex="0" title="Намалюйте ділянки польотів на карті.">?</span> ◐</label>
 <p v-if="drawnReason" class="field-error">Планування за цифровим двійником для цієї станції не налаштовано.</p>
 <div class="warning">Обов’язково позначте заборонені для польотів зони навколо перешкод: ліній електропередач, опор, вітрових турбін та автомагістралей!</div>

 <input ref="fileInput" hidden type="file" accept=".kml,.kmz" aria-label="Файл KML" @change="importFile">
 <label class="check-row"><input id="hotswap" v-model="hotswap" type="checkbox">Заміна акумуляторів <span class="help" tabindex="0" title="Дозволити заміну акумуляторів під час польотної кампанії.">?</span></label>
 <div class="form-actions"><AppButton variant="outline" :disabled="busy" @click="close">СКАСУВАТИ</AppButton><AppButton type="submit" :disabled="busy||sketch||!!validationError||!!preview"><span v-if="busy" class="spinner"></span>{{campaign?'ЗБЕРЕГТИ / ПЕРЕРАХУВАТИ':'СТВОРИТИ'}}</AppButton></div>
 </div>
 </fieldset></form><p v-if="!loaded&&error" role="alert" class="field-error">{{error}}</p>
</AppDialog>
</template>
<style scoped>

.campaign-date{position:relative}.windows-action{position:absolute;top:0;right:0;color:var(--blue);font-size:12px}.window-settings{padding:12px;border:1px solid #ddd;margin:12px 0}.window-settings button{color:var(--blue);margin:6px}.manual-window{display:flex;gap:6px}.manual-window label{min-width:0;flex:1}.manual-window input{font-size:12px;width:100%;box-sizing:border-box}
.import-preview{position:absolute;top:65px;left:15px;max-height:70%;overflow:auto;background:white;padding:16px;z-index:9;box-shadow:0 2px 8px #0004;font-size:13px}.import-preview button{color:var(--blue);margin:8px}.map-feedback{position:absolute;bottom:35px;left:8px;right:40px;background:white;padding:8px;z-index:8;font-size:12px;margin:0}
</style>
