<script setup lang="ts">
import { ref } from 'vue';
import { useRouter } from 'vue-router';
import { signIn } from '../composables/useAuth';
import { errorMessage } from '../api/client';
const router = useRouter();
const email = ref(''), password = ref(''), error = ref(''), busy = ref(false);
async function submit() { busy.value = true; error.value = ''; try { await signIn(email.value, password.value); password.value = ''; await router.push('/'); } catch(e) { error.value = errorMessage(e); } finally { busy.value = false; } }
</script>
<template><main class="main account-page"><h1>Увійти</h1><form @submit.prevent="submit"><label>Електронна пошта<input v-model="email" type="email" autocomplete="username" required></label><label>Пароль<input v-model="password" type="password" autocomplete="current-password" required></label><p role="alert">{{ error }}</p><button class="btn" :disabled="busy">УВІЙТИ</button></form><p>Для відновлення доступу зверніться до адміністратора.</p><RouterLink to="/register">Створити обліковий запис</RouterLink></main></template>
