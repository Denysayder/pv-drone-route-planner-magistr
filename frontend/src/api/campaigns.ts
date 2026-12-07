import type {FlightSettings} from './client';
export interface Vertex { id:string; coordinate:number[] }
export interface Area { id:string; name:string; vertices:Vertex[]; selected_edge:string[]|null; eb_id:string|null; purpose:'survey'|'transit';holes?:number[][][] }
export interface Zone { id:string; name:string; vertices:Vertex[] }
export interface Takeoff { id:string; name:string; coordinate:number[] }
export interface Geometry { crs:'EPSG:4326'; flight_areas:Area[]; exclusion_zones:Zone[]; takeoffs:Takeoff[]; evaluation_batches:{id:string; name:string}[] }
export interface Metrics { gross_area_m2:number; effective_area_m2:number; areas:{id:string; gross_area_m2:number; effective_area_m2:number; bearing_deg:number|null}[] }
export interface Campaign { export_capabilities?:{dji_wpml:{available:boolean;reason:string;reason_code:string}}; selected:boolean;result:PlanningResult|null; id:string; name:string; start_date:string; revision:number; status:string; created_by:string; created_at:string; input_hash:string; input_snapshot:{window_policy?:'manual'|'weather_forecast_v1';weather_snapshot?:{fetched_at:string;mounting_version:number;windows:{starts_at:string;ends_at:string}[]};flight_settings?:FlightSettings;manual_windows?:{starts_at:string;ends_at:string}[];geometry:Geometry; template_version:number; battery_hotswap:boolean; timezone:string; profiles?:{drone:{id:string;title:string};packages:{id:string;title:string}[]}}; job:{id:string; state:string; error_code:string;error_message:string} }
export const emptyGeometry = ():Geometry=>({crs:'EPSG:4326',flight_areas:[],exclusion_zones:[],takeoffs:[],evaluation_batches:[]});
export interface Waypoint {sequence:number;coordinate:number[];altitude_m:number|null;altitude_reference:string|null;speed_mps:number|null;heading_deg:number|null;actions:{type:string;[key:string]:unknown}[];duration_s:number;distance_m:number;segment_kind:string;sortie:number;elapsed_s:number}
export interface PlannedRoute {id:string;area_id:string;name:string;sequence:number;waypoints:Waypoint[];distance_m:number;duration_s:number|null;battery_estimate:number|null;nominal_agl_m:number|null;window_id:string;starts_at:string;coverage_fraction:number|null;strip_spacing_m:number;sortie_durations_s:number[]}
export interface PlannedWindow {id:string;local_date:string;starts_at:string;ends_at:string;timezone:string;source:string}
export interface PlanningResult {revision:number;input_hash:string;planner_version:string;routes:PlannedRoute[];windows:PlannedWindow[];assumptions:string[];execution_readiness:string;deleted_route_ids:string[]}
export interface FlightSample {
  t_s:number; coordinate:number[]; agl_m:number; ve_mps:number; vn_mps:number; vu_mps:number;
  error_m:number; phase:string;
}
export interface SimulationReport {
  engine:string; verdict:'passed'|'failed'|'limited'; route_id:string; revision:number;
  metrics:{
    planned_s:number; elapsed_s:number; duration_delta_s:number; distance_m:number;
    max_error_m:number; rms_error_m:number; checkpoints_total:number; checkpoints_reached:number;
    obstacle_clearance_m:number|null; captures:number; captures_skipped:number;
  };
  violations:Record<string,{count:number;first_t_s:number;first_sequence:number}>;
  sorties:{sortie:number;elapsed_s:number;budget_s:number|null;margin_s:number|null;landed:boolean}[];
  telemetry:FlightSample[];
}
