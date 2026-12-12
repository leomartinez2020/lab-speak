import { createRouter, createWebHistory } from 'vue-router'

import HomeView from '@/views/HomeView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', name: 'home', component: HomeView, meta: { title: 'LabSpeak' } },
    {
      path: '/words',
      name: 'words',
      component: () => import('@/views/WordListView.vue'),
      meta: { title: 'Words · LabSpeak' },
    },
    {
      path: '/words/:slug',
      name: 'practice',
      component: () => import('@/views/PracticeView.vue'),
      props: true,
      meta: { title: 'Practice · LabSpeak' },
    },
    {
      path: '/:pathMatch(.*)*',
      name: 'not-found',
      component: () => import('@/views/NotFoundView.vue'),
      meta: { title: 'Not found · LabSpeak' },
    },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

router.afterEach((to) => {
  document.title = (to.meta.title as string | undefined) ?? 'LabSpeak'
})

export default router
