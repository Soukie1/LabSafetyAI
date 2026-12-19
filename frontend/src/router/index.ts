import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/chat' },
    { path: '/chat', name: 'chat', component: () => import('../views/ChatView.vue'), meta: { title: '安全问答' } },
    { path: '/graph', name: 'graph', component: () => import('../views/GraphView.vue'), meta: { title: '知识图谱' } },
    { path: '/documents', name: 'documents', component: () => import('../views/DocumentsView.vue'), meta: { title: '知识库' } },
    { path: '/dashboard', name: 'dashboard', component: () => import('../views/DashboardView.vue'), meta: { title: '数据看板' } },
    { path: '/:pathMatch(.*)*', redirect: '/chat' },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

export default router
