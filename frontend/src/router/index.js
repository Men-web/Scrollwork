import { createRouter, createWebHashHistory } from 'vue-router'

const load = (name) => () => import(`../views/${name}.vue`)

// App.vue 已由 main.js 作为根组件挂载（含侧栏/外壳），
// 这里只放业务视图，绝不能再把 App.vue 设为路由组件，否则 RouterView 会递归渲染出第二个外壳。
export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', redirect: '/today' },
    { path: '/today', component: load('TodayView'), meta: { label: '总览', icon: 'today' } },
    { path: '/diary', component: load('DiaryView'), meta: { label: '日记', icon: 'diary' } },
    { path: '/diary/:day', component: load('DiaryView'), meta: { label: '日记', icon: 'diary' } },
    { path: '/favorites', component: load('FavoritesView'), meta: { label: '收藏', icon: 'bookmark' } },
    { path: '/favorites/:id', component: load('FavoriteDetailView'), meta: { label: '收藏', icon: 'bookmark' } },
    { path: '/files', redirect: '/favorites?tab=files' },
    { path: '/ledger', component: load('LedgerView'), meta: { label: '账本', icon: 'rows' } },
    { path: '/todos', component: load('TodoView'), meta: { label: '代办', icon: 'check' } },
    { path: '/screen-time', component: load('ScreenTimeView'), meta: { label: '屏幕时间', icon: 'clock' } },
    { path: '/chat', component: load('ChatView'), meta: { label: '聊天', icon: 'chat' } },
    { path: '/memory', redirect: '/today' },
    { path: '/import', component: load('ImportView'), meta: { label: '导入', icon: 'download' } },
    { path: '/settings', component: load('SettingsView'), meta: { label: '设置', icon: 'palette' } },
  ],
})
