import { h } from 'vue';
import { createRouter, createWebHashHistory } from 'vue-router';
import { auth, bootstrap, anonymous } from './composables/useAuth';
export const router = createRouter({
  history: createWebHashHistory(),
  scrollBehavior: () => ({top: 0}),
  routes: [
    {path:'/login',component:()=>import('./pages/LoginPage.vue'),meta:{public:true}},
    {path:'/register',component:()=>import('./pages/RegisterPage.vue'),meta:{public:true}},
    {path:'/session-error',component:{render:()=>h('main',{class:'main'},[h('h1','З’єднання недоступне'),h('p','Не вдалося перевірити ваш сеанс.'),h('button',{onClick:()=>location.reload()},'Спробувати ще раз')])},meta:{public:true}},
    {path:'/profile',component:()=>import('./pages/ProfilePage.vue')},
    {path:'/users',component:()=>import('./pages/UsersPage.vue'),meta:{admin:true}},
    {path:'/',component:()=>import('./pages/OverviewPage.vue')},
    {path:'/plants/:id?',component:()=>import('./pages/PlantsPage.vue')},
    {path:'/analyses/new',component:()=>import('./pages/NewAnalysisPage.vue')},
    {path:'/analyses/:id',redirect:to=>`/analyses/${to.params.id}/flights`},
    {path:'/analyses/:id/:tab(upload|download|edit|flights)',component:()=>import('./pages/AnalysisPage.vue')},
    {path:'/forbidden',component:{render:()=>h('main',{class:'main'},h('h1','Доступ заборонено'))}},
    {path:'/:pathMatch(.*)*',component:{render:()=>h('main',{class:'main'},h('h1','Сторінку не знайдено'))}},
  ],
});
router.beforeEach(async to=>{
  if(auth.status==='unknown' && !(to.path==='/session-error' && auth.error)) await bootstrap();
  if(auth.status==='unknown') return to.path==='/session-error' ? true : '/session-error';
  if(!to.meta.public && auth.status!=='authenticated')return '/login';
  if(auth.status==='authenticated'){
    if(auth.user?.mustChangePassword && to.path!=='/profile')return '/profile';
    if(to.meta.admin && auth.user?.role!=='ADMIN')return '/forbidden';
    if(['/login','/register','/session-error'].includes(to.path))return '/';
  }
});
window.addEventListener('session-expired',()=>{anonymous();void router.push('/login');});
window.addEventListener('password-required',()=>{if(auth.user)auth.user.mustChangePassword=true;void router.push('/profile');});
