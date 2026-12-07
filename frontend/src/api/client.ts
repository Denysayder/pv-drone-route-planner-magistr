import {fieldLabel} from '../locale';
export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public fields: Record<string, unknown> = {}) { super(message); }
}
let controller = new AbortController();
let generation = 0;
let csrf = '';
export function resetRequests() { controller.abort(); controller = new AbortController(); generation++; csrf = ''; }
export async function api<T>(path: string, method = 'GET', data?: unknown, options: {signal?: AbortSignal; headers?: Record<string,string>} = {}): Promise<T> {
  const epoch = generation;
  const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(10000), ...(options.signal ? [options.signal] : [])]);
  if (method !== 'GET' && !csrf) {
    const response = await fetch('/api/auth/csrf', { credentials: 'same-origin', signal });
    if (!response.ok) throw new ApiError(response.status, 'CSRF_BOOTSTRAP_FAILED', 'Не вдалося встановити з’єднання. Спробуйте ще раз.');
    const token = await response.json();
    if (epoch !== generation) throw new DOMException('Скасовано', 'AbortError');
    csrf = token.csrfToken;
  }
  const response = await fetch('/api' + path, { method, credentials: 'same-origin', signal,
    headers: { 'Content-Type': 'application/json', ...options.headers, ...(method !== 'GET' ? {'X-CSRFToken': csrf} : {}) },
    ...(data === undefined ? {} : {body: JSON.stringify(data)}) });
  const body = response.status === 204 ? null : await response.json();
  if (epoch !== generation) throw new DOMException('Скасовано', 'AbortError');
  if (!response.ok) {
    const error = new ApiError(response.status, body?.error?.code || 'REQUEST_FAILED', body?.error?.message || 'Не вдалося виконати запит.', body?.error?.fields);
    if (response.status === 401 && !path.startsWith('/auth/')) window.dispatchEvent(new Event('session-expired'));
    if (error.code === 'PASSWORD_CHANGE_REQUIRED') window.dispatchEvent(new Event('password-required'));
    throw error;
  }
  if (path === '/auth/login') csrf = '';
  return body as T;
}
export function errorMessage(error: unknown) {
  if (error instanceof ApiError) {
    const fields = Object.entries(error.fields).map(([k,v]) => `${fieldLabel(k)}: ${Array.isArray(v) ? v.join(' ') : v}`).join(' ');
    return `${error.message} ${fields}`.trim();
  }
  return error instanceof Error && error.name === 'AbortError' ? '' : 'Помилка з’єднання. Спробуйте ще раз.';
}
export interface User { id: string; name: string; email: string; role: 'ADMIN'|'OPERATOR'; isActive: boolean; mustChangePassword: boolean; created_at: string }
export interface FlightSettings {nominal_agl_m:number;survey_speed_mps:number;transit_speed_mps:number;front_overlap:number;side_overlap:number;reserve_fraction:number;battery_variant:string;endurance_s:number;ground_model:string}
export interface DroneCamera {endurance_s?:number;source_type?:string;source_url?:string;stream?:string;image_width_px?:number;image_height_px?:number;diagonal_fov_deg?:number;max_speed_mps?:number;planning_defaults?:FlightSettings;battery_options?:Record<string,{title:string;max_hover_s:number;max_flight_s:number}>}
export interface CatalogItem { id: string; title: string; version: number; planning_enabled?: boolean; camera?: DroneCamera|null; requirements?: {terrain?:string;preview_only?:boolean} }
export interface Plant { id: string; name: string; active?:boolean;location?:number[]|null;is_default?:boolean;packages: CatalogItem[]; drones: CatalogItem[];default_drone_id?:string|null }
export interface Analysis { id: string; plant: string; owner: string; author: string; name: string; acquisition_date: string; lifecycle_state: string; collection_open: boolean; package_snapshots: CatalogItem[]; drone_snapshot: CatalogItem; created_at: string; updated_at: string }
export interface Page<T> { count: number; next: string|null; previous: string|null; results: T[] }

export interface AnalysisPage extends Page<Analysis> { open_analysis: Analysis | null }

export interface MountingSettings {type:'fixed'|'tracked';orientation:'south'|'east_west'|'north';inclination_deg:number;fixed_direction:'east'|'west';tracking_mode:'optimal'|'level'}
