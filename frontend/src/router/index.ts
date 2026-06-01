import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { ElMessage } from 'element-plus'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'Login',
      component: () => import('@/views/auth/Login.vue'),
      meta: { public: true },
    },
    {
      path: '/register',
      name: 'Register',
      component: () => import('@/views/auth/Register.vue'),
      meta: { public: true },
    },
    {
      path: '/',
      name: 'Layout',
      component: () => import('@/layouts/MainLayout.vue'),
      children: [
        {
          path: '',
          name: 'Chat',
          component: () => import('@/views/chat/ChatView.vue'),
        },
        {
          path: 'knowledge',
          name: 'Knowledge',
          component: () => import('@/views/knowledge/KnowledgeView.vue'),
        },
        {
          path: 'web_pages',
          name: 'WebPages',
          component: () => import('@/views/webpage/WebPageView.vue'),
        },
        {
          path: 'admin',
          name: 'Admin',
          component: () => import('@/views/admin/AdminView.vue'),
        },
        {
          path: 'conversations/:id/trace',
          name: 'Trace',
          component: () => import('@/views/trace/TraceView.vue'),
        },
      ],
    },
  ],
})

router.beforeEach((to, _from, next) => {
  const authStore = useAuthStore()

  // 如果访问 admin 页面但不是管理员
  if (to.path === '/admin' && authStore.user && !authStore.user.is_superuser) {
    ElMessage.error('需要管理员权限')
    next('/')
    return
  }

  if (!to.meta.public && !authStore.isAuthenticated) {
    next('/login')
  } else if (to.meta.public && authStore.isAuthenticated) {
    next('/')
  } else {
    next()
  }
})

export default router
