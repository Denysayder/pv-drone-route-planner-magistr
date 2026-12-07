<script setup lang="ts">
import {displayName} from '../../locale';
import {onMounted,onBeforeUnmount,ref,watch,nextTick} from 'vue';
import Map from 'ol/Map';import View from 'ol/View';import Feature from 'ol/Feature';
import VectorSource from 'ol/source/Vector';import VectorLayer from 'ol/layer/Vector';import TileLayer from 'ol/layer/Tile';import type OSM from 'ol/source/OSM';import type XYZ from 'ol/source/XYZ';import {createBasemaps} from './basemaps';
import {Point,LineString,Polygon} from 'ol/geom';import {Style,Stroke,Fill,Circle as CircleStyle,Text} from 'ol/style';import {fromLonLat} from 'ol/proj';import {defaults as controls} from 'ol/control';
import ScaleLine from './UkrainianScaleLine';
import {extend, type Extent} from 'ol/extent';
import type {PlannedRoute,Geometry,FlightSample} from '../../api/campaigns';import MapTool from './MapTool.vue';
const props=defineProps<{route:PlannedRoute;geometry:Geometry;kind:'preview'|'viewer';full?:boolean;telemetry?:FlightSample[];simulationActive?:boolean}>();const emit=defineEmits<{expand:[];close:[]}>();
const target=ref<HTMLElement>(),selected=ref<number>();let map:Map|undefined,resize:ResizeObserver|undefined;
let plannedExtent:Extent|undefined;
const simulated = new VectorSource();
const solid = new Style({stroke:new Stroke({color:'#c84a36',width:3}),zIndex:1});
function fitPaths(){
 if(!map||!plannedExtent)return;
 const simulatedExtent = simulated.isEmpty() ? null : simulated.getExtent();
 const extent = simulatedExtent ? extend([...plannedExtent],simulatedExtent) : plannedExtent;
 map.getView().fit(extent,{padding:props.kind==='preview'?[30,15,20,15]:[70,50,50,50],maxZoom:20});
}
watch(()=>props.telemetry, samples=>{
 simulated.clear();
 if(samples?.length){
   const path=new Feature(new LineString(samples.map(sample=>fromLonLat(sample.coordinate))));
   path.setStyle(solid);simulated.addFeature(path);
   fitPaths();
 }
});
watch(()=>props.simulationActive,async()=>{
 await nextTick();map?.updateSize();fitPaths();
});
const {street,satellite}=createBasemaps();const satelliteOn=ref(true);let base:TileLayer<OSM|XYZ>;
function layer(){satelliteOn.value=!satelliteOn.value;base.setSource(satelliteOn.value?satellite:street);}
function zoom(delta:number){map?.getView().animate({zoom:(map.getView().getZoom()||17)+delta,duration:150});}
onMounted(()=>{const source=new VectorSource();
 for(const area of props.geometry.flight_areas){const f=new Feature(new Polygon([area.vertices.map(v=>fromLonLat(v.coordinate)).concat([fromLonLat(area.vertices[0]!.coordinate)]),...(area.holes||[]).map(r=>r.map(c=>fromLonLat(c)))]));f.setStyle(new Style({stroke:new Stroke({color:'#58a6c6',width:2}),fill:new Fill({color:'rgba(57,134,161,.14)'})}));source.addFeature(f);}
 for(const z of props.geometry.exclusion_zones){const f=new Feature(new Polygon([z.vertices.map(v=>fromLonLat(v.coordinate)).concat([fromLonLat(z.vertices[0]!.coordinate)])]));f.setStyle(new Style({stroke:new Stroke({color:'#d67a61',width:2,lineDash:[7,4]}),fill:new Fill({color:'rgba(185,86,59,.18)'})}));source.addFeature(f);}
 const path=new Feature(new LineString(props.route.waypoints.map(w=>fromLonLat(w.coordinate))));path.setStyle(new Style({stroke:new Stroke({color:'#d6f7e5',width:5})}));source.addFeature(path);
 for(const w of props.route.waypoints){const f=new Feature({geometry:new Point(fromLonLat(w.coordinate)),sequence:w.sequence});f.setStyle([new Style({image:new CircleStyle({radius:10,fill:new Fill({color:'#245d54'}),stroke:new Stroke({color:'#fff',width:1})}),text:new Text({text:String(w.sequence),font:'11px sans-serif',fill:new Fill({color:'white'})}),zIndex:2}),new Style({text:new Text({text:w.altitude_m===null?'—':`${w.altitude_m.toFixed(1)} м`,font:'11px sans-serif',offsetY:-23,fill:new Fill({color:'white'}),backgroundFill:new Fill({color:'#213337e6'}),padding:[3,3,3,3]}),zIndex:3})]);source.addFeature(f);}
 base=new TileLayer({source:satellite});
 map=new Map({target:target.value,layers:[base,new VectorLayer({source}),new VectorLayer({source:simulated})],controls:controls({zoom:false,rotate:false,attributionOptions:{tipLabel:'Джерела карти'}}).extend([new ScaleLine()]),view:new View({center:fromLonLat(props.route.waypoints[0]!.coordinate),zoom:17})});
 plannedExtent=path.getGeometry()!.getExtent();
 fitPaths();
 map.on('singleclick',e=>{selected.value=map?.forEachFeatureAtPixel(e.pixel,f=>f.get('sequence'));});
 resize=new ResizeObserver(()=>map?.updateSize());resize.observe(target.value!);
});
watch(()=>props.full,async()=>{await nextTick();map?.updateSize();});onBeforeUnmount(()=>{resize?.disconnect();map?.setTarget(undefined);});
</script>
<template><div class="map route-map" :class="{full}" :data-basemap="satelliteOn?'satellite':'street'" :data-map="kind" :data-route-id="route.id"><div ref="target" class="scene" aria-label="Маршрут польоту" tabindex="0"></div><div class="map-title">{{displayName(route.name)}} [{{route.duration_s===null?'—':Math.ceil(route.duration_s/60)+' хв'}}, {{(route.distance_m/1000).toFixed(2)}} км]</div><div class="map-toolbar"><div></div><div class="map-tools"><MapTool icon="layers" label="Змінити тип карти" :aria-pressed="satelliteOn" @click="layer"/><MapTool icon="expand" :label="full?'Згорнути карту':'Розгорнути карту'" @click="emit('expand')"/><MapTool icon="close" :label="kind==='viewer'?'Закрити перегляд маршруту':'Закрити попередній перегляд маршруту'" @click="emit('close')"/></div></div><div class="zoom"><button aria-label="Збільшити" @click="zoom(1)">+</button><button aria-label="Зменшити" @click="zoom(-1)">−</button></div><div v-if="selected" class="point-detail">Точка маршруту {{selected}}</div></div></template>
<style scoped>.route-map{position:relative;min-height:180px}.route-map :deep(.ol-scale-line){bottom:10px;background:#fffc;color:#333}.route-map :deep(.ol-scale-line-inner){color:#333;border-color:#555}.route-map :deep(.ol-attribution){font-size:10px}</style>
