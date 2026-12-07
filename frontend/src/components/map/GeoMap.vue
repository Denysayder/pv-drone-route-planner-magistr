<script setup lang="ts">
import {displayName} from '../../locale';
import { computed, ref, onMounted, onBeforeUnmount, watch, nextTick } from 'vue';
import Map from 'ol/Map';
import View from 'ol/View';
import Feature from 'ol/Feature';
import Polygon from 'ol/geom/Polygon';
import Point from 'ol/geom/Point';
import LineString from 'ol/geom/LineString';
import MultiPoint from 'ol/geom/MultiPoint';
import VectorSource from 'ol/source/Vector';
import VectorLayer from 'ol/layer/Vector';
import TileLayer from 'ol/layer/Tile';
import {createBasemaps} from './basemaps';
import Icon from 'ol/style/Icon';
import {primaryAction} from 'ol/events/condition';
import AppIcon from '../ui/AppIcon.vue';
import {icons} from '../../data/icons';
import Draw from 'ol/interaction/Draw';
import Modify from 'ol/interaction/Modify';
import {fromLonLat,toLonLat} from 'ol/proj';
import {Style,Stroke,Fill,Circle as CircleStyle,Text} from 'ol/style';
import {getArea} from 'ol/sphere';
import {defaults as controls} from 'ol/control';
import {api,errorMessage} from '../../api/client';
import type {Geometry,Area,Zone} from '../../api/campaigns';
import MapTool from './MapTool.vue';
const props=defineProps<{modelValue:Geometry;center:number[]|null;plantName?:string;large:boolean;totalArea?:number;areaMetrics?:{id:string;gross_area_m2:number}[];canSave?:boolean;busy?:boolean;previewOpen?:boolean}>();
const emit=defineEmits<{'update:modelValue':[Geometry];expand:[];sketch:[boolean];savePlant:[];importKml:[];cancelImport:[]}>();
const target=ref<HTMLElement>(),mode=ref('flight_areas'),search=ref(false),query=ref(''),message=ref(''),batchName=ref('');
const viewCenter=ref<number[]>([]),resolution=ref(0),selected=ref(''),contextOpen=ref(false),hint=ref(''),hintPosition=ref([0,0]),draftCount=ref(0);
const results=ref<{label:string;coordinate:number[]}[]>([]);
const searching=ref(false),searched=ref(false);
const selectedRow=computed<Area|Zone|import('../../api/campaigns').Takeoff|undefined>(()=>[...props.modelValue.flight_areas,...props.modelValue.exclusion_zones,...props.modelValue.takeoffs].find(r=>r.id===selected.value));
const missingDirections=computed(()=>props.modelValue.flight_areas.filter(a=>a.purpose==='survey'&&!a.selected_edge).length);
let map:Map,draw:Draw|undefined,modify:Modify,resize:ResizeObserver,searchAbort:AbortController|undefined;
const source=new VectorSource<Feature<Polygon|Point>>(),directions=new VectorSource<Feature<LineString>>(),hatches=new VectorSource<Feature<LineString>>();
const markers=new VectorSource<Feature<Point>>();
const plantLocation=new VectorSource<Feature<Point>>();
const locationZoom=14;
function syncLocation(){
 plantLocation.clear();
 if(!props.center)return;
 const point=new Feature(new Point(fromLonLat(props.center)));
 point.setStyle(new Style({image:new CircleStyle({radius:6,fill:new Fill({color:'#257d76'}),stroke:new Stroke({color:'white',width:2})}),text:new Text({text:displayName(props.plantName||'Розташування станції'),font:'13px sans-serif',offsetY:-20,fill:new Fill({color:'#264f49'}),stroke:new Stroke({color:'white',width:4})})}));
 plantLocation.addFeature(point);
}
const id=()=>crypto.randomUUID();
function clone():Geometry{return JSON.parse(JSON.stringify(props.modelValue));}
function changed(g:Geometry){emit('update:modelValue',g);}
function hatch(row:Area){
 if(!row.selected_edge||row.purpose==='transit')return;
 const pair=row.selected_edge.map(id=>row.vertices.find(v=>v.id===id));if(!pair[0]||!pair[1])return;
 const a=fromLonLat(pair[0].coordinate),b=fromLonLat(pair[1].coordinate),dx=b[0]!-a[0]!,dy=b[1]!-a[1]!,length=Math.hypot(dx,dy);if(!length)return;
 const d=[dx/length,dy/length],n=[-d[1]!,d[0]!];
 const pts=row.vertices.map(v=>{const c=fromLonLat(v.coordinate);return [c[0]!*d[0]!+c[1]!*d[1]!,c[0]!*n[0]!+c[1]!*n[1]!];});
 const lo=Math.min(...pts.map(p=>p[1]!)),hi=Math.max(...pts.map(p=>p[1]!));
 for(let stripe=1;stripe<25;stripe++){const t=lo+(hi-lo)*stripe/25;const hits:number[]=[];pts.forEach((p,i)=>{const q=pts[(i+1)%pts.length]!;if((p[1]!<=t&&q[1]!>t)||(q[1]!<=t&&p[1]!>t))hits.push(p[0]!+(t-p[1]!)*(q[0]!-p[0]!)/(q[1]!-p[1]!));});hits.sort((x,y)=>x-y);for(let j=0;j+1<hits.length;j+=2)hatches.addFeature(new Feature(new LineString([hits[j]!,hits[j+1]!].map(u=>[u*d[0]!+t*n[0]!,u*d[1]!+t*n[1]!]))));}
}

const {street,satellite}=createBasemaps();
const satelliteOn=ref(true);
const base=new TileLayer({source:satellite});
function toggleLayer(){satelliteOn.value=!satelliteOn.value;base.setSource(satelliteOn.value?satellite:street);}
const noFlyCanvas=document.createElement('canvas');noFlyCanvas.width=10;noFlyCanvas.height=10;
const noFlyContext=noFlyCanvas.getContext('2d')!;noFlyContext.fillStyle='#b9563b25';noFlyContext.fillRect(0,0,10,10);noFlyContext.strokeStyle='#e79a7a99';noFlyContext.lineWidth=1;noFlyContext.beginPath();noFlyContext.moveTo(0,10);noFlyContext.lineTo(10,0);noFlyContext.stroke();
const noFlyFill=noFlyContext.createPattern(noFlyCanvas,'repeat')!;
function style(f:any){const red=f.get('kind')==='exclusion_zones';return new Style({stroke:new Stroke({color:red?'#d67a61':'#58a6c6',width:2.5,lineDash:red?[7,4]:undefined}),fill:new Fill({color:red?noFlyFill:'#3986a12b'})});}
const takeoffIcon=new Icon({src:'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="28" height="28" viewBox="0 0 24 24"><rect x="1" y="1" width="22" height="22" rx="4" fill="#244d47"/><path d="${icons.takeoff}" fill="none" stroke="#d9fff0" stroke-width="2"/></svg>`)});
function sync(){if(!map)return;source.clear();directions.clear();hatches.clear();markers.clear();
 for(const key of ['flight_areas','exclusion_zones','takeoffs'] as const)for(const row of props.modelValue[key]){
  if('vertices'in row&&!row.vertices.length)continue;
  const geom='vertices'in row?new Polygon([[...row.vertices.map(v=>fromLonLat(v.coordinate)),fromLonLat(row.vertices[0]!.coordinate)],...('holes' in row ? (row.holes||[]).map(r=>[...r.map(c=>fromLonLat(c)),fromLonLat(r[0]!)]) : [])]):new Point(fromLonLat(row.coordinate));
  const f=new Feature({geometry:geom,kind:key,name:row.name});f.setId(row.id);if(key==='takeoffs')f.setStyle(new Style({image:takeoffIcon}));source.addFeature(f);
  if(geom instanceof Polygon){const marker=new Feature({geometry:geom.getInteriorPoint(),remove:row.id,kind:key});marker.setStyle(new Style({image:new CircleStyle({radius:12,fill:new Fill({color:'white'})}),text:new Text({text:'×',font:'23px sans-serif',fill:new Fill({color:'red'})}),zIndex:10}));markers.addFeature(marker);
   if(key==='flight_areas'){const label=new Feature({geometry:geom.getInteriorPoint(),area:row.id});label.setStyle(new Style({text:new Text({text:`${((props.areaMetrics?.find(a=>a.id===row.id)?.gross_area_m2??getArea(geom))/10000).toFixed(2)} га`,font:'12px sans-serif',offsetY:30,padding:[3,4,3,4],backgroundFill:new Fill({color:'#ffffffe0'})}),zIndex:9}));markers.addFeature(label);}
  }
  if('selected_edge'in row&&row.selected_edge){hatch(row);const pair=row.selected_edge.map(v=>row.vertices.find(x=>x.id===v));if(pair.every(Boolean))directions.addFeature(new Feature(new LineString(pair.map(v=>fromLonLat(v!.coordinate)))));}
 }
}
function fit(){map.getView().cancelAnimations();if(source.getFeatures().length)map.getView().fit(source.getExtent()!,{padding:[65,65,45,45],maxZoom:19});else {map.getView().setCenter(fromLonLat(props.center||[0,0]));map.getView().setZoom(props.center?locationZoom:2);}}
function edgeAt(pixel:number[]){let best=10,hit:{row:Area;index:number}|undefined;for(const row of props.modelValue.flight_areas)row.vertices.forEach((v,i)=>{const a=map.getPixelFromCoordinate(fromLonLat(v.coordinate)),b=map.getPixelFromCoordinate(fromLonLat(row.vertices[(i+1)%row.vertices.length]!.coordinate));const dx=b[0]!-a[0]!,dy=b[1]!-a[1]!,t=Math.max(0,Math.min(1,((pixel[0]!-a[0]!)*dx+(pixel[1]!-a[1]!)*dy)/(dx*dx+dy*dy)));const dist=Math.hypot(pixel[0]!-a[0]!-t*dx,pixel[1]!-a[1]!-t*dy);if(dist<best){best=dist;hit={row,index:i};}});return hit;}
function selectEdge(pixel:number[]){const edge=edgeAt(pixel);if(!edge)return;const g=clone(),row=g.flight_areas.find(a=>a.id===edge.row.id)!;row.selected_edge=[row.vertices[edge.index]!.id,row.vertices[(edge.index+1)%row.vertices.length]!.id];selected.value=row.id;changed(g);}
function selectDirection(){setMode('direction');}
function markerAt(pixel:number[]){return map.forEachFeatureAtPixel(pixel,f=>f,{layerFilter:l=>(l as VectorLayer).getSource()===markers,hitTolerance:2});}
function abort(){draw?.abortDrawing();draftCount.value=0;emit('sketch',false);}
function outside(event:PointerEvent){if(draftCount.value&&!target.value?.closest('.map')?.contains(event.target as Node))abort();}
function setMode(value:string){abort();contextOpen.value=false;hint.value='';mode.value=value;if(draw)map.removeInteraction(draw);draw=undefined;modify.setActive(value==='edit');
 if(['flight_areas','exclusion_zones','takeoffs'].includes(value)){
  const color=value==='exclusion_zones'?'#d67a61':'#58a6c6';
  let vertices:number[][]=[];
  const pointStyle=new Style({image:new CircleStyle({radius:4,fill:new Fill({color})})});
  // Only committed segments and vertices are solid; the cursor gets an open guide.
  const sketchStyle=new Style({geometry:()=>new LineString(vertices),stroke:new Stroke({color,width:3})});
  const vertexStyle=new Style({geometry:()=>new MultiPoint(vertices),image:new CircleStyle({radius:4,fill:new Fill({color:'white'}),stroke:new Stroke({color,width:1.5})})});
  const guideStyle=new Style({geometry:f=>new LineString((f.getGeometry() as LineString).getCoordinates().slice(-2)),stroke:new Stroke({color,width:1.5,lineDash:[5,5]})});
  draw=new Draw({
   type:value==='takeoffs'?'Point':'Polygon',stopClick:true,freehandCondition:()=>false,snapTolerance:12,
   condition:e=>!props.busy&&primaryAction(e)&&(draftCount.value>0||(!markerAt(e.pixel)&&!(mode.value==='flight_areas'&&edgeAt(e.pixel)))),
   finishCondition:e=>{
    if(value==='takeoffs')return true;
    if(vertices.length<3||new Polygon([[...vertices,vertices[0]!]]).getArea()===0)return false;
    const first=map.getPixelFromCoordinate(vertices[0]!);
    return Math.hypot(e.pixel[0]!-first[0]!,e.pixel[1]!-first[1]!)<=12;
   },
   geometryFunction:value==='takeoffs'?undefined:(coordinates,geometry)=>{
    const points=(coordinates as number[][][])[0]!;
    // OpenLayers keeps an extra cursor coordinate, which is not a placed vertex.
    vertices=points.slice(0,-1);draftCount.value=vertices.length;
    const polygon=(geometry as Polygon|undefined)||new Polygon([]);
    polygon.setCoordinates([[...points,points[0]!]]);return polygon;
   },
   style:f=>value==='takeoffs'?pointStyle:f.getGeometry()?.getType()==='Polygon'?[sketchStyle,vertexStyle]:f.getGeometry()?.getType()==='LineString'?[guideStyle]:[],
  });
  draw.on('drawstart',()=>{draftCount.value=1;emit('sketch',true);});
  draw.on('drawabort',()=>{draftCount.value=0;emit('sketch',false);});
  draw.on('drawend',e=>{draftCount.value=0;emit('sketch',false);const g=clone(),geom=e.feature.getGeometry()!;
   if(geom instanceof Point)g.takeoffs.push({id:id(),name:`Точка зльоту ${g.takeoffs.length+1}`,coordinate:toLonLat(geom.getCoordinates())});
   else if(geom instanceof Polygon){const vertices=geom.getCoordinates()[0]!.slice(0,-1).map(c=>({id:id(),coordinate:toLonLat(c)}));if(value==='flight_areas')g.flight_areas.push({id:id(),name:`Ділянка ${g.flight_areas.length+1}`,vertices,selected_edge:null,eb_id:null,purpose:'survey'});else g.exclusion_zones.push({id:id(),name:`Заборонена зона ${g.exclusion_zones.length+1}`,vertices});}changed(g);
  });map.addInteraction(draw);
 }
}
function removeFeature(featureId:string){const g=clone();for(const key of ['flight_areas','exclusion_zones','takeoffs'] as const)(g[key] as any)=g[key].filter(r=>r.id!==featureId);changed(g);contextOpen.value=false;}
function addBatch(){const g=clone(),batch={id:id(),name:batchName.value.trim()||`Група оцінювання ${g.evaluation_batches.length+1}`};g.evaluation_batches.push(batch);const row=g.flight_areas.find(r=>r.id===selected.value);if(row)row.eb_id=batch.id;changed(g);batchName.value='';}
function patchRow(field:string,value:any){const g=clone();const row=[...g.flight_areas,...g.exclusion_zones,...g.takeoffs].find(r=>r.id===selected.value);if(row){(row as any)[field]=value;changed(g);}}
function patchBatch(batchId:string,name:string){const g=clone();g.evaluation_batches.find(b=>b.id===batchId)!.name=name;changed(g);}
function deleteBatch(batchId:string){const g=clone();g.evaluation_batches=g.evaluation_batches.filter(b=>b.id!==batchId);g.flight_areas.forEach(a=>{if(a.eb_id===batchId)a.eb_id=null;});changed(g);}
function escape(e:KeyboardEvent){if(e.key!=='Escape'||e.defaultPrevented||props.busy)return;const consume=()=>{e.preventDefault();e.stopImmediatePropagation();};if(props.previewOpen){consume();emit('cancelImport');}else if(search.value){consume();search.value=false;searchAbort?.abort();}else if(contextOpen.value){consume();contextOpen.value=false;if(mode.value==='edit')setMode('flight_areas');}else if(draftCount.value){consume();abort();}else if(props.large){consume();emit('expand');}}
function updateVertices(row:Area|Zone,coords:number[][]){const old=row.vertices;const same=(a:number[],b:number[])=>Math.abs(a[0]!-b[0]!)<1e-9&&Math.abs(a[1]!-b[1]!)<1e-9;const used=new Set<string>();const remaining=old.filter(v=>!coords.some(c=>same(c,v.coordinate)));row.vertices=coords.map((c,index)=>{let v=old.find(v=>!used.has(v.id)&&same(v.coordinate,c));if(!v&&coords.length===old.length)v=old[index];if(!v&&coords.length===old.length&&remaining.length===1)v=remaining[0];if(v)used.add(v.id);return {id:v?.id||id(),coordinate:c};});if('selected_edge'in row&&row.selected_edge){const ids=row.vertices.map(v=>v.id);const index=ids.indexOf(row.selected_edge[0]!);if(index<0||ids[(index+1)%ids.length]!==row.selected_edge[1])row.selected_edge=null;}}

function resetSearch(){searchAbort?.abort();results.value=[];message.value='';searching.value=false;searched.value=false;}
async function find(){
 resetSearch();const q=query.value.trim();if(!q)return;
 const request=new AbortController();searchAbort=request;searching.value=true;
 try{const r=await api<{results:typeof results.value;message?:string}>('/geocode?q='+encodeURIComponent(q),'GET',undefined,{signal:request.signal});if(!request.signal.aborted){results.value=r.results;message.value=r.message||'';searched.value=true;}}
 catch(e){if(!request.signal.aborted)message.value=errorMessage(e)||'Час очікування пошуку адреси вичерпано. Спробуйте ще раз.';}
 finally{if(searchAbort===request)searching.value=false;}
}
function locate(c:number[]){abort();map.getView().cancelAnimations();map.getView().animate({center:fromLonLat(c),zoom:17,duration:250});search.value=false;}
function zoom(delta:number){map.getView().adjustZoom(delta);}
onMounted(()=>{
 syncLocation();
 map=new Map({target:target.value,layers:[base,new VectorLayer({source:plantLocation}),new VectorLayer({source,style}),new VectorLayer({source:hatches,style:new Style({stroke:new Stroke({color:'#a8e0d0',width:1.2})})}),new VectorLayer({source:directions,style:new Style({stroke:new Stroke({color:'#e4f5e9',width:6})})}),new VectorLayer({source:markers})],view:new View({center:fromLonLat(props.center||[0,0]),zoom:props.center?locationZoom:2}),controls:controls({zoom:false,rotate:false,attributionOptions:{tipLabel:'Джерела карти'}})});
 modify=new Modify({source});modify.setActive(false);map.addInteraction(modify);
 modify.on('modifyend',event=>{const g=clone();for(const f of event.features.getArray()){const key=f.get('kind') as 'flight_areas'|'exclusion_zones'|'takeoffs';const row=g[key].find(x=>x.id===f.getId()),geom=f.getGeometry();if(row&&'vertices'in row&&geom instanceof Polygon){updateVertices(row,geom.getCoordinates()[0]!.slice(0,-1).map(c=>toLonLat(c)));if('purpose'in row&&geom.getCoordinates().length>1)row.holes=geom.getCoordinates().slice(1).map(r=>r.slice(0,-1).map(c=>toLonLat(c)));}else if(row&&'coordinate'in row&&geom instanceof Point)row.coordinate=toLonLat(geom.getCoordinates());}changed(g);});
 map.on('click',event=>{if(props.busy||draftCount.value||mode.value==='edit')return;if(mode.value==='direction'){selectEdge(event.pixel);return;}const marker=markerAt(event.pixel);if(marker?.get('area')){selected.value=marker.get('area');contextOpen.value=true;return;}if(marker?.get('remove')){removeFeature(marker.get('remove'));return;}if(mode.value==='flight_areas')selectEdge(event.pixel);});
 map.on('pointermove',event=>{if(event.dragging||draftCount.value){hint.value='';return;}const f=map.forEachFeatureAtPixel(event.pixel,f=>f,{layerFilter:l=>(l as VectorLayer).getSource()===source});hint.value=mode.value==='direction'?(edgeAt(event.pixel)?'Виберіть ребро полігона для польоту вздовж фотоелектричних модулів':'Натисніть синю сторону полігона, щоб вибрати напрямок польоту'):f?.get('kind')==='takeoffs'?'Точка зльоту':mode.value==='flight_areas'&&edgeAt(event.pixel)?'Виберіть ребро полігона для польоту вздовж фотоелектричних модулів':mode.value==='takeoffs'?'Натисніть, щоб розмістити точку зльоту':mode.value==='exclusion_zones'?'Намалюйте заборонену для польотів зону':mode.value==='edit'?'Перетягніть вершину; Alt + клацання — видалення':'Намалюйте ділянку польотів';hintPosition.value=[Math.max(4,Math.min(event.pixel[0]!+15,(map.getSize()?.[0]||800)-330)),event.pixel[1]!+20];});
 map.getViewport()!.addEventListener('contextmenu',e=>{e.preventDefault();if(props.busy||draftCount.value)return;const f=map.forEachFeatureAtPixel(map.getEventPixel(e),f=>f,{layerFilter:l=>(l as VectorLayer).getSource()===source});if(f){selected.value=String(f.getId());contextOpen.value=true;}});
 map.on('moveend',()=>{viewCenter.value=map.getView().getCenter()||[];resolution.value=map.getView().getResolution()||0;});sync();fit();setMode('flight_areas');resize=new ResizeObserver(()=>map.updateSize());resize.observe(target.value!);document.addEventListener('keydown',escape,true);document.addEventListener('pointerdown',outside,true);
});
watch(search,async value=>{if(!value){searchAbort?.abort();searching.value=false;}await nextTick();if(value)target.value?.parentElement?.querySelector<HTMLInputElement>('.map-search input')?.focus();else target.value?.parentElement?.querySelector<HTMLButtonElement>('[aria-label="Знайти місце"]')?.focus();});
watch(()=>props.modelValue,sync,{deep:true});watch(()=>props.areaMetrics,()=>{for(const marker of markers.getFeatures()){const area=props.areaMetrics?.find(a=>a.id===marker.get('area'));const style=marker.getStyle();if(area&&style instanceof Style){style.getText()?.setText(`${(area.gross_area_m2/10000).toFixed(2)} га`);marker.changed();}}});watch(()=>props.large,async()=>{const old=map.getSize()!,res=map.getView().getResolution()!;await nextTick();map.updateSize();const size=map.getSize()!;map.getView().setResolution(res*(props.large?Math.max:Math.min)(old[0]!/size[0]!,old[1]!/size[1]!));});
watch(()=>props.busy,value=>{draw?.setActive(!value);modify?.setActive(!value&&mode.value==='edit');});
watch(()=>[props.center,props.plantName],()=>{syncLocation();if(map&&!source.getFeatures().length)fit();});
onBeforeUnmount(()=>{searchAbort?.abort();resize?.disconnect();document.removeEventListener('keydown',escape,true);document.removeEventListener('pointerdown',outside,true);map?.dispose();});
defineExpose({abort,fit,selectDirection});
</script>
<template><div class="map geo-map" :class="{'small-map':!large,large}" :data-focus-scope="large?'true':undefined" :data-basemap="satelliteOn?'satellite':'street'" :data-mode="mode" :data-draft-count="draftCount" :data-map-center="JSON.stringify(viewCenter)" :data-resolution="resolution" @pointerleave="hint=''">
<div ref="target" class="scene" tabindex="0" aria-label="Географічний редактор ділянок польотів"></div>
<div v-if="large" class="map-title">Загальна площа польотів: {{totalArea===undefined?'…':(totalArea/10000).toFixed(2)}} га</div>
<div class="map-toolbar"><div><MapTool icon="search" label="Знайти місце" @click="search=!search"/></div><div class="map-tools">
<div v-if="large" class="eb"><input v-model="batchName" aria-label="Додати групу оцінювання" placeholder="Додати групу оцінювання" @keydown.enter.prevent="addBatch"><button type="button" aria-label="Додати групу оцінювання" @click="addBatch">+</button></div>
<MapTool icon="takeoff" label="Натисніть, щоб розмістити точку зльоту" :class="{blue:mode==='takeoffs',active:mode==='takeoffs'}" :aria-pressed="mode==='takeoffs'" @click="setMode(mode==='takeoffs'?'flight_areas':'takeoffs')"/>
<MapTool icon="drone" label="Перемкнути малювання ділянок польотів / заборонених зон" :class="[mode==='exclusion_zones'?'red':'blue',{active:mode==='flight_areas'||mode==='exclusion_zones'}]" :aria-pressed="mode==='flight_areas'||mode==='exclusion_zones'" @click="setMode(mode==='exclusion_zones'?'flight_areas':'exclusion_zones')"/>
<MapTool icon="layers" label="Змінити тип карти" :aria-pressed="satelliteOn" @click="toggleLayer"/>
<span v-if="large" class="kml"><MapTool icon="file" label="Імпортувати KML" class="blue" @click="emit('importKml')"/></span>
<MapTool icon="expand" :label="large?'Згорнути карту':'Розгорнути карту'" @click="emit('expand')"/>
</div></div>
<div v-if="mode==='direction'" class="direction-help" role="status">{{missingDirections?`Натисніть синю сторону полігона, щоб задати напрямок польоту. Залишилося ділянок: ${missingDirections}.`:'Напрямки польотів вибрано. Натисніть іншу сторону, щоб змінити напрямок.'}}</div>
<div class="zoom"><button type="button" aria-label="Збільшити" @click="zoom(1)">+</button><button type="button" aria-label="Зменшити" @click="zoom(-1)">−</button></div>
<button v-if="canSave" type="button" class="map-save" :disabled="busy" @click="emit('savePlant')">ЗБЕРЕГТИ ДЛЯ СТАНЦІЇ</button>
<div v-if="search" class="map-search" :aria-busy="searching">
<div class="search-input"><button type="button" class="search-submit" aria-label="Пошук" :disabled="searching||!query.trim()" @click="find"><AppIcon name="search"/></button><input v-model="query" aria-label="Пошук координат або адреси" placeholder="Місто, вулиця або довгота, широта" @input="resetSearch" @keydown.enter.prevent.stop="find"><button type="button" aria-label="Закрити пошук" @click="search=false">×</button></div>
<div role="status" class="search-status">{{searching?'Пошук…':message||((searched&&!results.length)?'Адрес не знайдено. Спробуйте вказати місто, вулицю та номер будинку.':'')}}</div>
<button v-for="(r,index) in results" :key="index" type="button" class="result" @click="locate(r.coordinate)">{{r.label}}</button>
<footer>{{!searched&&!searching&&!message?'Натисніть Enter або значок пошуку. ':''}}© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">Учасники OpenStreetMap</a></footer>
</div>
<div v-if="contextOpen&&selectedRow" class="area-context" role="dialog" aria-label="Редагувати об’єкт карти">
<button type="button" class="close" aria-label="Закрити редактор об’єкта" @click="contextOpen=false;setMode('flight_areas')">×</button>
<label>Назва<input :value="displayName(selectedRow.name)" aria-label="Назва об’єкта" @change="patchRow('name',($event.target as HTMLInputElement).value)"></label>
<template v-if="'purpose'in selectedRow"><label>Призначення<select :value="selectedRow.purpose" aria-label="Призначення ділянки" @change="patchRow('purpose',($event.target as HTMLSelectElement).value)"><option value="survey">Знімання</option><option value="transit">Переліт</option></select></label><label>Група оцінювання<select :value="selectedRow.eb_id||''" aria-label="Група оцінювання ділянки" @change="patchRow('eb_id',($event.target as HTMLSelectElement).value||null)"><option value="">Без групи оцінювання</option><option v-for="b in modelValue.evaluation_batches" :key="b.id" :value="b.id">{{displayName(b.name)}}</option></select></label>
<div v-for="b in modelValue.evaluation_batches" :key="b.id" class="batch-edit"><input :value="displayName(b.name)" aria-label="Назва групи оцінювання" @change="patchBatch(b.id,($event.target as HTMLInputElement).value)"><button type="button" aria-label="Видалити групу оцінювання" @click="deleteBatch(b.id)">×</button></div></template>
<button type="button" @click="setMode('edit');contextOpen=true">Редагувати вершини / положення</button><p v-if="mode==='edit'">Перетягніть для переміщення; Alt + клацання по вершині — видалення.</p><button type="button" @click="removeFeature(selectedRow.id)">Видалити об’єкт</button>
</div>
<div class="map-hint" :class="{visible:!!hint&&!contextOpen&&!search}" :style="{left:`${hintPosition[0]}px`,top:`${hintPosition[1]}px`}">{{hint}}</div><slot/>
</div></template>
<style scoped>
.search-submit{display:flex;align-items:center;justify-content:center;flex-shrink:0;padding:5px}.search-submit:disabled{opacity:.45}.search-status:empty{display:none}.search-status{padding:8px 10px;font-size:13px}.map-search footer a{color:inherit}.map-search button.result:focus-visible{outline:2px solid var(--blue);outline-offset:-2px;background:#eee}.map-search button.result{white-space:normal;overflow-wrap:anywhere}
.direction-help{position:absolute;top:56px;left:10px;right:10px;width:fit-content;max-width:calc(100% - 20px);background:white;padding:8px;font-size:12px;z-index:3;pointer-events:none}
.geo-map .scene{width:100%;height:100%}.geo-map :deep(.ol-attribution){bottom:0;font-size:9px}.area-context{position:absolute;top:65px;right:15px;width:250px;max-height:75%;overflow:auto;background:white;box-shadow:0 2px 8px #0004;padding:14px;z-index:8;font-size:12px}.area-context label{display:block;margin:8px 0}.area-context input,.area-context select{font-size:12px;height:32px}.area-context button{color:var(--blue);margin:5px}.batch-edit{display:flex}.small-map .map-search{width:calc(100% - 18px)}
@media(max-width:1300px){.geo-map.large .map-title{top:60px;left:50%}}
</style>
