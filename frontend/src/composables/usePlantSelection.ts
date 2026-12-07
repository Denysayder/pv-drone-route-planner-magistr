import type { Plant } from '../api/client';
import { auth } from './useAuth';

// Store only the selected catalog ID, separately for each signed-in user.
function storageKey() { return auth.user ? `selected-plant:${auth.user.id}` : ''; }
export function rememberPlant(id: string) {
  const key = storageKey();
  if (key && id) { try { sessionStorage.setItem(key, id); } catch { /* Storage may be disabled. */ } }
}
export function choosePlant(catalog: Plant[], requested?: unknown) {
  const plants = catalog.filter(p => p.active !== false);
  let remembered = '';
  const key = storageKey();
  if (key) { try { remembered = sessionStorage.getItem(key) || ''; } catch { /* Use catalog defaults. */ } }
  // Accept the pre-hash link previously printed by the registration command.
  const legacy = new URLSearchParams(window.location.search).get('plant');
  if (legacy) {
    const url = new URL(window.location.href);
    url.searchParams.delete('plant');
    window.history.replaceState(window.history.state, '', url);
  }
  const explicit = typeof requested === 'string' ? requested : undefined;
  const plant = plants.find(p => p.id === explicit)
    || plants.find(p => p.id === legacy)
    || plants.find(p => p.id === remembered)
    || plants.find(p => p.is_default)
    || plants.find(p => p.location)
    || plants[0];
  if (plant) rememberPlant(plant.id);
  return plant?.id || '';
}
