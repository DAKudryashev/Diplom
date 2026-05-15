import { createRouter, createWebHistory } from 'vue-router'
import { getAccessToken } from '../api/client'

const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/LoginView.vue'),
    meta: { public: true },
  },
  {
    path: '/',
    component: () => import('../layouts/AppLayout.vue'),
    children: [
      { path: '', redirect: { name: 'targets' } },
      {
        path: 'targets',
        name: 'targets',
        component: () => import('../views/TargetsView.vue'),
      },
      {
        path: 'software-modules',
        name: 'software-modules',
        component: () => import('../views/PlaceholderView.vue'),
        props: { title: 'Software Modules' },
      },
      {
        path: 'distribution-sets',
        name: 'distribution-sets',
        component: () => import('../views/PlaceholderView.vue'),
        props: { title: 'Distribution Sets' },
      },
      {
        path: 'rollouts',
        name: 'rollouts',
        component: () => import('../views/PlaceholderView.vue'),
        props: { title: 'Rollouts' },
      },
    ],
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  const token = getAccessToken()

  if (to.meta.public) {
    if (token && to.name === 'login') {
      return { name: 'targets' }
    }
    return true
  }

  if (!token) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }

  return true
})

export default router
