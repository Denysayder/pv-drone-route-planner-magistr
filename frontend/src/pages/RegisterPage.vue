<script setup lang="ts">
import { ref } from 'vue';
import { useRouter } from 'vue-router';
import { api, errorMessage } from '../api/client';
const router = useRouter();
const name=ref(''), email=ref(''), password=ref(''), confirmation=ref(''), error=ref(''), busy=ref(false);
async function submit() { error.value=''; if(password.value!==confirmation.value) {error.value='Паролі не збігаються.';return;} busy.value=true; try { await api('/auth/register','POST',{name:name.value,email:email.value,password:password.value}); password.value=confirmation.value=''; await router.push('/login'); } catch(e){error.value=errorMessage(e);} finally{busy.value=false;} }
</script>
<template><main class="main account-page"><h1>Створити обліковий запис</h1><form @submit.prevent="submit"><label>Ім’я<input v-model="name" autocomplete="name" maxlength="150" required></label><label>Електронна пошта<input v-model="email" type="email" autocomplete="username" required></label><label>Пароль (15–128 символів)<input v-model="password" type="password" minlength="15" maxlength="128" autocomplete="new-password" required></label><label>Підтвердіть пароль<input v-model="confirmation" type="password" autocomplete="new-password" required></label><p role="alert">{{error}}</p><button class="btn" :disabled="busy">ЗАРЕЄСТРУВАТИСЯ</button></form><RouterLink to="/login">Увійти</RouterLink></main></template>
