<script setup lang="ts">
import {nextTick, onBeforeUnmount, onMounted, ref, watch} from 'vue';
import {api, errorMessage} from '../api/client';
import type {FlightSample, SimulationReport} from '../api/campaigns';

const props = defineProps<{endpoint:string}>();
const report = defineModel<SimulationReport|null>({required:true});
const pending = ref(false), error = ref(''), scenario = ref('nominal');
const chart = ref<HTMLCanvasElement>(), panel = ref<HTMLElement>();
let observer:ResizeObserver|undefined, alive = true;

const options = {
  nominal:{},
  drift:{wind_east_mps:1},
  reduced:{battery_scale:.6},
};
const labels:Record<string,string> = {
  OUTSIDE_ENVELOPE:'Вихід за межі польоту', OBSTACLE_INTRUSION:'Вхід у заборонену зону',
  CLEARANCE_LOST:'Порушення захисного зазору', OUTSIDE_SURVEY_AREA:'Вихід за межі ділянки знімання',
  ALTITUDE_LIMIT:'Порушення обмеження висоти', CAMERA_INTERVAL:'Порушення інтервалу знімання',
  CAPTURE_OUTSIDE_SURVEY:'Кадр поза умовами знімання', WAYPOINT_MISSED:'Контрольну точку не досягнуто',
  BATTERY_DEPLETED:'Ресурс вичерпано', RESERVE_EXCEEDED:'Вичерпано резерв', ROUTE_INCOMPLETE:'Маршрут перервано',
  WINDOW_OVERRUN:'Перевищено тривалість вікна', SPEED_EXCEEDED:'Перевищено задану швидкість',
  NEXT_ROUTE_CONFLICT:'Бракує часу на підготовку наступного маршруту',
};
const verdicts = {passed:'Пройдено', failed:'Виявлено порушення', limited:'Ресурс невідомий'};
const fmt = (n:number|null, digits=1) => n===null ? '—' : n.toLocaleString('uk-UA', {maximumFractionDigits:digits});

async function run() {
  pending.value = true;
  error.value = '';
  report.value = null;
  try {
    const data = await api<SimulationReport>(props.endpoint,'POST', options[scenario.value as keyof typeof options]);
    if (alive) report.value = data;
  } catch (e) {
    if (alive) error.value = errorMessage(e);
  } finally {
    if (alive) pending.value = false;
  }
}

function download() {
  if (!report.value) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(report.value, null, 2)], {type:'application/json'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = `simulation-${report.value.route_id}-r${report.value.revision}.json`;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url), 1000);
}

function draw() {
  const samples = report.value?.telemetry;
  const canvas = chart.value, ctx = canvas?.getContext('2d');
  if (!samples?.length || !canvas || !ctx) return;
  const width = canvas.clientWidth;
  if (width < 60) return;
  const height = 240, ratio = window.devicePixelRatio || 1;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  ctx.scale(ratio, ratio);
  const left = 40, plotWidth = width - left - 12, duration = Math.max(1, samples[samples.length-1]!.t_s);
  const plots:[string, string, (s:FlightSample)=>number][] = [
    ['Висота, м','#285b87',s=>s.agl_m],
    ['Горизонтальна швидкість, м/с','#276455',s=>Math.hypot(s.ve_mps,s.vn_mps)],
    ['Відхилення, м','#ae452f',s=>s.error_m],
  ];
  ctx.font = '11px system-ui';
  for (const [i,[label,color,value]] of plots.entries()) {
    const y = 17 + 72*i, h = 47;
    const maximum = Math.max(0.1, samples.reduce((max, sample)=>Math.max(max,value(sample)),0));
    ctx.fillStyle = '#43515a';
    ctx.fillText(label,left,y-4);
    ctx.fillText(fmt(maximum),0,y+7);
    ctx.fillText('0',0,y+h);
    ctx.strokeStyle = '#bac5ca';
    ctx.strokeRect(left,y,plotWidth,h);
    ctx.beginPath();
    for (const [index,s] of samples.entries()) {
      const px = left + plotWidth * s.t_s / duration;
      const py = y+h-h*value(s)/maximum;
      if (index===0) ctx.moveTo(px,py);
      else ctx.lineTo(px,py);
    }
    ctx.strokeStyle = color;
    ctx.stroke();
  }
  ctx.fillText('0 с',left,234);
  ctx.textAlign = 'right';
  ctx.fillText(`${fmt(duration)} с`,width-12,234);
}
watch(report, async()=>{await nextTick(); draw();});
onMounted(()=>{
  observer = new ResizeObserver(draw);
  if (panel.value) observer.observe(panel.value);
  draw();
});
onBeforeUnmount(()=>{alive=false;observer?.disconnect();});
</script>

<template>
  <section ref="panel" class="simulation-panel" aria-label="Перевірка виконання маршруту">
    <p class="mode">Кінематична модель · рівна поверхня</p>
    <form @submit.prevent="run">
      <label for="simulation-scenario">Умови виконання</label>
      <select id="simulation-scenario" v-model="scenario" :disabled="pending">
        <option value="nominal">Номінальні</option>
        <option value="drift">Знос на схід · 1 м/с</option>
        <option value="reduced">60% ресурсу батареї</option>
      </select>
      <button class="run" :disabled="pending" type="submit">{{pending?'Виконується…':'Запустити симуляцію'}}</button>
    </form>
    <p v-if="error" role="alert">{{error}}</p>
    <template v-if="report">
      <h3 :class="report.verdict" role="status">{{verdicts[report.verdict]}}</h3>
      <p class="legend"><span class="planned"></span> План <span class="simulated"></span> Симуляція</p>
      <dl>
        <dt>Час, план / симуляція</dt><dd>{{fmt(report.metrics.planned_s)}} / {{fmt(report.metrics.elapsed_s)}} с</dd>
        <dt>Досягнуті точки</dt><dd>{{report.metrics.checkpoints_reached}} / {{report.metrics.checkpoints_total}}</dd>
        <dt>Максимальне / RMS відхилення</dt><dd>{{fmt(report.metrics.max_error_m,3)}} / {{fmt(report.metrics.rms_error_m,3)}} м</dd>
        <dt>Найменший зазор до забороненої зони</dt><dd>{{fmt(report.metrics.obstacle_clearance_m,3)}} {{report.metrics.obstacle_clearance_m===null?'':'м'}}</dd>
        <dt>Змодельовані / пропущені кадри</dt><dd>{{report.metrics.captures}} / {{report.metrics.captures_skipped}}</dd>
      </dl>
      <ul v-if="Object.keys(report.violations).length">
        <li v-for="(issue,code) in report.violations" :key="code">
          {{labels[code] || code}} · {{fmt(issue.first_t_s)}} с · етап {{issue.first_sequence}}
        </li>
      </ul>
      <h4>Вильоти</h4>
      <table>
        <thead><tr><th>№</th><th>Час, с</th><th>Запас, с</th><th>Посадка</th></tr></thead>
        <tbody>
          <tr v-for="sortie in report.sorties" :key="sortie.sortie">
            <td>{{sortie.sortie}}</td><td>{{fmt(sortie.elapsed_s)}}</td><td>{{fmt(sortie.margin_s)}}</td>
            <td>{{sortie.landed?'Так':'Ні'}}</td>
          </tr>
        </tbody>
      </table>
      <canvas ref="chart" role="img" aria-label="Висота, горизонтальна швидкість і відхилення за часом"></canvas>
      <button type="button" @click="download">Завантажити телеметрію та звіт</button>
    </template>
  </section>
</template>

<style scoped>
.simulation-panel{padding:14px 16px;color:#26353b;font-size:13px;overflow-wrap:anywhere}
.mode{margin:0 0 10px;color:#52646e}
form{display:grid;grid-template-columns:1fr;gap:6px}
select,button{padding:7px 9px;font:inherit}
.run{color:white;background:#245d54;border:1px solid #245d54;border-radius:4px}
.passed{color:#245d54}.failed{color:#9e3021}.limited{color:#7a550d}
.legend{display:flex;align-items:center;gap:7px}
.legend span{width:21px;border-top:3px solid #648b7e}
.legend .simulated{border-color:#c84a36;margin-left:5px}
dl{display:grid;grid-template-columns: 1fr auto;gap:5px 12px}
dd{margin:0;text-align:right}
ul{padding-left:18px}
h4{margin-bottom:5px}
canvas{display:block;width:100%;height:240px;margin:10px 0}
</style>
