<script setup lang="ts">
import { ref } from 'vue';
import { useRouter } from 'vue-router';
import { auth, signOut } from '../composables/useAuth';
import { errorMessage } from '../api/client';
import AppIcon from "./ui/AppIcon.vue";
const router = useRouter();
const accountError = ref('');
const accountMenu = ref<HTMLDetailsElement>();
function closeMenu() { if (accountMenu.value) accountMenu.value.open = false; }
async function logout() { try { await signOut(); await router.push('/login'); } catch(e) { accountError.value = errorMessage(e); } }
</script>
<template>
  <div class="app-workspace">
  <header class="workspace-rail">
    <RouterLink class="brand" to="/" aria-label="Огляд інспекцій">
      <svg class="brand-mark" viewBox="0 0 48 48" aria-hidden="true"><path d="M6 34 24 7l18 27H6Zm9-5h18L24 15 15 29Zm9 5v8M6 42h36"/></svg></RouterLink>
    <nav aria-label="Головна навігація">
      <button :class="{active:$route.path.startsWith('/plants')}" @click="$router.push('/plants')">СТАНЦІЇ</button
      ><button :class="{active:!$route.path.startsWith('/plants')}" @click="$router.push('/')">АНАЛІЗИ</button
      ><button disabled>ДОКУМЕНТАЦІЯ</button>
    </nav>
    <div class="right">
      <details v-if="auth.user" ref="accountMenu" class="account-menu" @keydown.esc="closeMenu"><summary aria-label="Меню облікового запису">Обліковий запис</summary><div class="account-actions"><span>{{auth.user.name}}</span><span class="subtext">{{auth.user.role==='ADMIN'?'Адміністратор':'Оператор'}}</span><RouterLink to="/profile" @click="closeMenu">Профіль</RouterLink><RouterLink v-if="auth.user.role==='ADMIN'" to="/users" @click="closeMenu">Користувачі</RouterLink><button @click="logout">Вийти</button><span v-if="accountError" role="alert">{{accountError}}</span></div></details>
      <button class="settings" aria-label="Налаштування" @click="$router.push('/profile')">
        <AppIcon name="settings" />
      </button>
    </div>
  </header>
  <div class="workspace-content"><slot /></div>
  </div>
</template>
