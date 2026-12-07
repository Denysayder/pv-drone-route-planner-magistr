<script setup lang="ts">
import { ref } from 'vue';
import { useRouter } from 'vue-router';
import { api, errorMessage } from '../api/client';
import { auth, anonymous } from '../composables/useAuth';
const router=useRouter(), currentPassword=ref(''), newPassword=ref(''), confirmation=ref(''), error=ref(''), busy=ref(false);
async function submit(){error.value=''; if(newPassword.value!==confirmation.value){error.value='Паролі не збігаються.';return;} busy.value=true;try{await api('/auth/change-password','POST',{currentPassword:currentPassword.value,newPassword:newPassword.value}); anonymous();await router.push('/login');}catch(e){error.value=errorMessage(e);}finally{busy.value=false;}}
</script>
<template><main class="main account-page"><h1>Профіль</h1><p>{{auth.user?.name}} · {{auth.user?.email}} · {{auth.user?.role==='ADMIN'?'Адміністратор':'Оператор'}}</p><p v-if="auth.user?.mustChangePassword" class="notice">Змініть тимчасовий пароль, щоб продовжити.</p><form @submit.prevent="submit"><label>Поточний пароль<input v-model="currentPassword" type="password" autocomplete="current-password" required></label><label>Новий пароль<input v-model="newPassword" type="password" minlength="15" maxlength="128" autocomplete="new-password" required></label><label>Підтвердіть новий пароль<input v-model="confirmation" type="password" autocomplete="new-password" required></label><p role="alert">{{error}}</p><button class="btn" :disabled="busy">ЗМІНИТИ ПАРОЛЬ</button></form></main></template>
