<script setup lang="ts">
import {ref} from 'vue';
import type {Geometry, PlannedRoute, SimulationReport} from '../api/campaigns';
import SimulationPanel from '../components/SimulationPanel.vue';
import RouteMap from '../components/map/RouteMap.vue';
import AppDialog from '../components/ui/AppDialog.vue';
import AppIcon from '../components/ui/AppIcon.vue';
import {actionLabel} from '../locale';

defineProps<{route:PlannedRoute; geometry:Geometry; simulationEndpoint:string}>();
const emit = defineEmits<{close:[]}>();
const full = ref(false);
const simOpen = ref(false);
const report = ref<SimulationReport|null>(null);
</script>

<template>
  <AppDialog label="Перегляд маршруту польоту" variant="viewer-scrim" @close="emit('close')">
    <RouteMap
      :route="route" :geometry="geometry" :telemetry="report?.telemetry" :simulation-active="simOpen" kind="viewer" :full="full"
      @expand="full=!full" @close="emit('close')"
    />
    <aside class="waypoints" :class="{'simulation-active': simOpen}">
      <div class="viewer-modes">
        <button type="button" :aria-pressed="!simOpen" @click="simOpen=false">Точки маршруту</button>
        <button type="button" :aria-pressed="simOpen" @click="simOpen=true">Симуляція</button>
      </div>
      <SimulationPanel v-show="simOpen" v-model="report" :endpoint="simulationEndpoint"/>
      <table v-show="!simOpen">
        <thead><tr><th>Ідентифікатор</th><th>Швидкість</th><th>Курс</th><th>Дії</th></tr></thead>
        <tbody>
          <tr v-for="point in route.waypoints" :key="point.sequence">
            <td>{{point.sequence}}</td>
            <td>{{point.speed_mps===null?'—':point.speed_mps+' м/с'}}</td>
            <td :title="point.heading_deg===null?'Вертикальний / стаціонарний':point.heading_deg.toFixed(1)+'° від істинної півночі'">
              <span v-if="point.heading_deg!==null" class="heading-arrow" :style="{transform:`rotate(${point.heading_deg}deg)`}">↑</span>
              <span v-else>—</span>
            </td>
            <td>
              <span v-for="(action,i) in point.actions" :key="i" :title="actionLabel(action.type)"
                    :aria-label="actionLabel(action.type)" class="waypoint-action">
                <AppIcon :name="action.type.startsWith('camera')?'camera':'action'"/>
                <span v-if="action.type==='camera_stop'" class="camera-off">╲</span>
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </aside>
  </AppDialog>
</template>

<style scoped>
.heading-arrow{display:inline-block}
.waypoint-action{position:relative;margin-right:5px}
.camera-off{position:absolute;left:0}
.viewer-modes{display:flex;gap:5px;padding:8px;position:sticky;top:0;background:white;z-index:2}
.viewer-modes button{padding:6px 9px}
.viewer-modes [aria-pressed=true]{font-weight:bold;border-color:#245d54}
.waypoints>table th{top:45px}
:deep(.simulation-panel th){position:static}
@media(min-width:950px){
  :global(.viewer:has(.simulation-active):not(:has(.map.full))){flex-direction:row}
  .waypoints.simulation-active{width:min(36vw,440px);flex:none;max-height:none;border-top:0;border-left:1px solid #bac9c8}
  :global(.viewer:has(.map.full)) .waypoints.simulation-active{width:100%;max-height:38vh}
}
</style>
