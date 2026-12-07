<script setup lang="ts">
import { ref, onMounted } from 'vue';
import { useRouter } from 'vue-router';
import { api, errorMessage, type User, type Page } from '../api/client';
import { auth, anonymous } from '../composables/useAuth';
const router=useRouter(), rows=ref<User[]>([]), error=ref(''), page=ref(1), count=ref(0), busy=ref(false);
async function load(){try{const data=await api<Page<User>>(`/users?page=${page.value}`);rows.value=data.results;count.value=data.count;}catch(e){error.value=errorMessage(e);}}
async function save(user: User){busy.value=true;error.value='';try{await api(`/users/${user.id}`,'PATCH',{role:user.role,isActive:user.isActive});if(user.id===auth.user?.id){anonymous();await router.push('/login');}else await load();}catch(e){error.value=errorMessage(e);await load();}finally{busy.value=false;}}
onMounted(load);
</script>
<template><main class="main"><h1>Користувачі</h1><p role="alert">{{error}}</p><table class="overview-table"><thead><tr><th>Ім’я / електронна пошта</th><th>Роль</th><th>Активний</th><th>Дата реєстрації</th><th></th></tr></thead><tbody><tr v-for="user in rows" :key="user.id"><td>{{user.name}}<span class="subtext">{{user.email}}</span></td><td><select v-model="user.role" :disabled="user.id===auth.user?.id" :aria-label="`Роль для ${user.email}`"><option value="OPERATOR">Оператор</option><option value="ADMIN">Адміністратор</option></select></td><td><input v-model="user.isActive" :disabled="user.id===auth.user?.id" type="checkbox" :aria-label="`Активність для ${user.email}`"></td><td>{{new Date(user.created_at).toLocaleDateString('uk-UA')}}</td><td><button class="btn" :disabled="busy||user.id===auth.user?.id" @click="save(user)">Зберегти</button></td></tr></tbody></table><div class="pager"><button :disabled="page===1" @click="page--;load()">Назад</button><span>Усього: {{count}}</span><button :disabled="page*10>=count" @click="page++;load()">Далі</button></div></main></template>
