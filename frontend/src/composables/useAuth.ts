import { reactive } from 'vue';
import { api, ApiError, resetRequests, errorMessage, type User } from '../api/client';
export const auth = reactive({ user: null as User|null, status: 'unknown' as 'unknown'|'authenticated'|'anonymous', error: '', generation: 0 });
let pending: Promise<void>|null = null;
export function clearPrivate() { resetRequests(); auth.generation++; }
export function anonymous() { clearPrivate(); auth.user = null; auth.status = 'anonymous'; auth.error = ''; }
export async function bootstrap() {
  if (pending) return pending;
  const epoch = auth.generation;
  pending = (async () => {
    try { const user = await api<User>('/auth/me'); if (epoch === auth.generation) { auth.user = user; auth.status = 'authenticated'; auth.error = ''; } }
    catch (e) { if (epoch !== auth.generation) return; if (e instanceof ApiError && e.status === 401) anonymous(); else { auth.status = 'unknown'; auth.error = errorMessage(e); } }
    finally { pending = null; }
  })();
  return pending;
}
export async function signIn(email: string, password: string) {
  resetRequests(); auth.user = null; auth.status = 'anonymous'; auth.error = '';
  const user = await api<User>('/auth/login', 'POST', {email, password});
  clearPrivate(); auth.user = user; auth.status = 'authenticated'; auth.error = '';
}
export async function signOut() { await api('/auth/logout', 'POST'); anonymous(); }
