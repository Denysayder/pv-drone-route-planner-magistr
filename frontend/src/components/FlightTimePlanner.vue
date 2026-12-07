<script setup lang="ts">
import {ref,watch,computed,onBeforeUnmount,nextTick} from 'vue';
import {api,ApiError,errorMessage,type MountingSettings} from '../api/client';
import {auth} from '../composables/useAuth';
import AppDialog from './ui/AppDialog.vue';
import AppButton from './ui/AppButton.vue';
interface Sample {time:string;poa_wm2:number|null;cloud_percent:number|null}
interface Window {starts_at:string;ends_at:string;duration_s:number}
interface Day {date:string;samples:Sample[];windows:Window[];state:string}
interface Forecast {poa_available?:boolean;timezone_confirmed?:boolean;location_source?:string;mode:string;timezone:string;source:string;fetched_at:string|null;computed_at?:string;stale:boolean;message:string;days:Day[]}
const props=defineProps<{plantId:string}>();
const mode=ref('daily'),page=ref(0),data=ref<Forecast>(),loading=ref(false),error=ref(''),editing=ref(false),saving=ref(false),editError=ref(''),version=ref(0),plantTimezone=ref('');
const settings=ref<MountingSettings>({type:'fixed',orientation:'south',inclination_deg:30,fixed_direction:'east',tracking_mode:'optimal'});
const days=computed(()=>data.value?.days.slice(page.value,page.value+3)||[]);
let revision=0,alive=true,controller:AbortController|undefined;
onBeforeUnmount(()=>{alive=false;revision++;controller?.abort();});
async function load(){const current=++revision;controller?.abort();controller=new AbortController();loading.value=true;data.value=undefined;error.value='';page.value=0;try{const result=await api<Forecast>(`/plants/${props.plantId}/flight-time-planner?mode=${mode.value}`,'GET',undefined,{signal:controller.signal});if(alive&&current===revision)data.value=result;}catch(e){if(alive&&current===revision)error.value=mode.value==='monthly'&&e instanceof ApiError&&['MOUNTING_REQUIRED','NO_TIMEZONE'].includes(e.code)?'Для місячної оцінки сонячного випромінювання потрібні налаштування панелей і часовий пояс станції. Щоденний прогноз хмарності доступний без них.':errorMessage(e);}finally{if(alive&&current===revision)loading.value=false;}}
watch([()=>props.plantId,mode],load,{immediate:true});
async function switchMode(value:string){mode.value=value;await nextTick();document.getElementById(`weather-${props.plantId}-${value}`)?.focus();}
async function edit(){editing.value=true;editError.value='';saving.value=true;try{const r=await api<{settings:MountingSettings|null;version:number;timezone:string}>(`/plants/${props.plantId}/mounting`);if(!alive)return;version.value=r.version;plantTimezone.value=r.timezone;if(r.settings)settings.value={...r.settings};}catch(e){if(alive)editError.value=errorMessage(e);}finally{saving.value=false;}}
async function save(){if(saving.value)return;saving.value=true;editError.value='';try{if(settings.value.type==='tracked')settings.value.orientation='east_west';await api(`/plants/${props.plantId}/mounting`,'PUT',{settings:settings.value,expected_version:version.value,timezone:plantTimezone.value});if(!alive)return;editing.value=false;await load();}catch(e){if(alive)editError.value=errorMessage(e);}finally{saving.value=false;}}
function local(s:string){return new Intl.DateTimeFormat('uk-UA',{timeZone:data.value?.timezone,hour:'2-digit',minute:'2-digit'}).format(new Date(s));}
function dayLabel(d:string){return new Intl.DateTimeFormat('uk-UA',{month:'short',day:'numeric',year:'numeric',timeZone:'UTC'}).format(new Date(d+'T12:00:00Z'));}
function x(s:string,day:Day){const zone=data.value?.timezone||'UTC';const parts=new Intl.DateTimeFormat('uk-UA',{timeZone:zone,hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(s));const [h,m]=parts.split(':').map(Number);const localDate=new Intl.DateTimeFormat('en-CA',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(s));return 42+((localDate>day.date?24:h!+m!/60)/24)*280;}
const y=(v:number,cloud=false)=>180-Math.min(cloud?100:1200,Math.max(0,v))/(cloud?100:1200)*150;
function line(day:Day,cloud=false){return day.samples.filter(s=>cloud?s.cloud_percent!==null:s.poa_wm2!==null).map(s=>`${x(s.time,day)},${y(cloud?s.cloud_percent!:s.poa_wm2!,cloud)}`).join(' ');}
</script>
<template>
<section class="flight-time-planner" aria-labelledby="weather-title">
 <div class="planner-heading"><h2 id="weather-title">Планувальник часу польотів</h2><AppButton v-if="auth.user?.role==='ADMIN'" variant="outline" @click="edit">РЕДАГУВАТИ</AppButton></div>
 <div class="tabs" role="tablist" aria-label="Режим прогнозу"><button v-for="m in ['daily','monthly']" :id="`weather-${plantId}-${m}`" :key="m" role="tab" :aria-selected="mode===m" :tabindex="mode===m?0:-1" :aria-controls="`weather-panel-${plantId}`" :class="{current:mode===m}" @click="mode=m" @keydown.right.prevent="switchMode(mode==='daily'?'monthly':'daily')" @keydown.left.prevent="switchMode(mode==='daily'?'monthly':'daily')" @keydown.home.prevent="switchMode('daily')" @keydown.end.prevent="switchMode('monthly')">{{m==='daily'?'За днями':'За місяцями'}}</button></div>
 <div :id="`weather-panel-${plantId}`" role="tabpanel" :aria-labelledby="`weather-${plantId}-${mode}`">
 <p class="subtext">{{mode==='daily'?(data?.poa_available===false?'Прогноз хмарності на 16 днів':'Прогноз погоди на 16 днів · опроміненість панелей ≥ 600 Вт/м² та хмарність < 10%.'):'Оцінка за ясного неба на 12 місяців · типовий день — 15-те число · без прогнозу хмарності.'}}</p>
 <p v-if="loading" role="status">Завантаження… <span class="spinner"></span></p>
 <p v-if="error" role="alert">{{error}} <button @click="load">Спробувати ще раз</button></p>
 <template v-if="data"><p v-if="data.message" :class="{'weather-stale':data.stale}" :role="data.stale?'alert':undefined">{{data.message}}</p>
 <div class="weather-pager"><button aria-label="Попередні дні прогнозу" :disabled="page===0" @click="page=Math.max(0,page-3)">‹</button><span>{{data.timezone}}<template v-if="data.timezone_confirmed===false"> · часовий пояс станції не налаштовано</template></span><button aria-label="Наступні дні прогнозу" :disabled="page+3>=data.days.length" @click="page+=3">›</button></div>
 <div class="weather-days"><article v-for="day in days" :key="day.date" class="weather-day"><h3>{{dayLabel(day.date)}}</h3><p v-if="day.state==='no_inputs'" class="no-window">Немає даних для прогнозу</p><p v-else-if="day.state==='setup_required'" class="subtext">Для інтервалів інспекції налаштуйте панелі та часовий пояс</p><p v-else-if="!day.windows.length" class="no-window">Немає інтервалів польотів</p><p v-for="w in day.windows" :key="w.starts_at" class="window-label">{{local(w.starts_at)}} – {{local(w.ends_at)}} ({{Math.floor(w.duration_s/3600)}} год {{Math.floor(w.duration_s%3600/60)}} хв)</p>
 <svg viewBox="0 0 365 215" role="img" :aria-label="`${day.date} ${mode==='daily'?'Опроміненість панелей і прогноз хмарності':'Опроміненість панелей за ясного неба'}`">
 <rect x="42" y="30" width="280" height="150" fill="#f6f9f7" stroke="#ddd"/>
 <rect v-for="w in day.windows" :key="w.starts_at" :x="x(w.starts_at,day)" y="30" :width="Math.max(0,x(w.ends_at,day)-x(w.starts_at,day))" height="150" fill="#dceee1" stroke="#7b9e82"/>
 <line v-if="data.poa_available!==false" x1="42" x2="322" :y1="y(600)" :y2="y(600)" stroke="#ae854c" stroke-dasharray="4 4"/>
 <line v-if="mode==='daily'" x1="42" x2="322" :y1="y(10,true)" :y2="y(10,true)" stroke="#63869e" stroke-dasharray="4 4"/>
 <polyline v-if="data.poa_available!==false" :points="line(day)" fill="none" stroke="#b8843e" stroke-width="2"/><polyline v-if="mode==='daily'" :points="line(day,true)" fill="none" stroke="#497a98" stroke-width="2"/>
 <g font-size="10" fill="#666"><text v-if="data.poa_available!==false" x="2" y="17">Вт/м²</text><text v-if="mode==='daily'" x="338" y="17">%</text><template v-if="data.poa_available!==false"><text v-for="v in [0,600,1200]" :key="v" x="6" :y="y(v)+3">{{v}}</text></template><template v-if="mode==='daily'"><text v-for="v in [0,50,100]" :key="v" x="329" :y="y(v,true)+3">{{v}}</text></template><text v-for="h in [0,6,12,18,24]" :key="h" :x="42+h/24*280-9" y="199">{{String(h).padStart(2,'0')}}:00</text></g>
 </svg></article></div>
 <p class="subtext weather-legend"><span v-if="data.poa_available!==false">● Опроміненість панелей (Вт/м²)</span><span v-else>Для оцінки сонячного випромінювання налаштуйте панелі</span> <span v-if="mode==='daily'">● Хмарність (%)</span> <template v-if="data.poa_available!==false&&data.timezone_confirmed!==false">· зеленим: {{mode==='daily'?'інтервали польотів':'можливі інтервали за ясного неба'}}</template></p>
 <p v-if="data.location_source?.startsWith('campaign_')" class="subtext">Розташування зі збереженої польотної кампанії.</p>
 <p class="subtext">Джерело: <a v-if="mode==='daily'" href="https://open-meteo.com/" target="_blank" rel="noopener">Open-Meteo</a><span v-else>Модель ясного неба pvlib</span><template v-if="data.fetched_at"> · Отримано {{new Date(data.fetched_at).toLocaleString('uk-UA',{timeZone:data.timezone})}}</template></p>
 <p class="subtext">Перед польотом перевірте фактичні умови на місці. {{mode==='monthly'?'Оцінка за ясного неба зазвичай перевищує фактичну опроміненість.':''}}</p></template>
 </div>
 <AppDialog v-if="editing" label="Налаштування панелей" @close="!saving&&(editing=false)"><button class="close" aria-label="Закрити налаштування панелей" :disabled="saving" @click="editing=false">×</button><h2>Налаштування панелей</h2><p class="subtext">Зміни застосовуються до цієї станції.</p><form @submit.prevent="save"><fieldset class="campaign-fields" :disabled="saving">
 <div class="group"><label class="field-label" for="mounting-type">Тип кріплення</label><select id="mounting-type" v-model="settings.type" @change="settings.type==='tracked'&&(settings.orientation='east_west')"><option value="fixed">Стаціонарне</option><option value="tracked">Зі стеженням за сонцем</option></select></div>
 <div class="group"><label class="field-label" for="module-orientation">Орієнтація модулів</label><select id="module-orientation" v-model="settings.orientation" :disabled="settings.type==='tracked'"><option value="south">Південь</option><option value="east_west">Схід — захід</option><option value="north">Північ</option></select></div>
 <div v-if="settings.type==='fixed'" class="group"><label class="field-label" for="module-inclination">Нахил модулів (°)</label><input id="module-inclination" v-model.number="settings.inclination_deg" type="number" min="0" max="90" step="0.1" required></div>
 <div v-if="settings.type==='fixed'&&settings.orientation==='east_west'" class="group"><label class="field-label" for="fixed-direction">Напрямок</label><select id="fixed-direction" v-model="settings.fixed_direction"><option value="east">Схід</option><option value="west">Захід</option></select></div>
 <div v-if="settings.type==='tracked'" class="group"><label class="field-label" for="tracking-mode">Режим стеження</label><select id="tracking-mode" v-model="settings.tracking_mode"><option value="optimal">Оптимальний інтервал польотів (до 30°)</option><option value="level">Усі модулі горизонтальні (0°)</option></select></div>
 <div class="group"><label class="field-label" for="plant-timezone">Часовий пояс станції</label><input id="plant-timezone" v-model="plantTimezone" placeholder="Europe/Kyiv" required></div>
 <p v-if="editError" role="alert">{{editError}}</p><div class="form-actions"><AppButton variant="outline" @click="editing=false">СКАСУВАТИ</AppButton><AppButton type="submit"><span v-if="saving" class="spinner"></span>ЗБЕРЕГТИ</AppButton></div></fieldset></form></AppDialog>
</section>
</template>
<style scoped>
.flight-time-planner{margin-top:40px}.planner-heading,.weather-pager{display:flex;align-items:center;justify-content:space-between;gap:20px}.planner-heading h2{margin:0 0 20px}.weather-pager{justify-content:center;margin:20px 0}.weather-pager button{color:var(--blue);font-size:28px;padding:0 15px}.weather-pager button:disabled{color:#bbb}.weather-days{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px}.weather-day{min-width:0;border:1px solid #ddd;padding:12px}.weather-day h3{font-size:16px;margin:0 0 10px}.weather-day p{font-size:13px;margin:6px 0}.weather-day svg{width:100%;display:block}.window-label{color:#397a3d}.no-window{color:#b03f3f}.weather-stale{color:#a34d0c}.weather-legend span:first-child{color:#916d39}.weather-legend span:nth-child(2){color:#497a98}@media(max-width:800px){.weather-days{grid-template-columns:1fr}}
</style>
