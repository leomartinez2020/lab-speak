import { fileURLToPath, URL } from 'node:url'

import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import vueDevTools from 'vite-plugin-vue-devtools'

// In development, Django runs on :8000; in production Firebase Hosting rewrites
// the same paths to Cloud Run, so the app always calls same-origin URLs.
const backend = 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [vue(), vueDevTools()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    proxy: {
      '/api': backend,
      '/admin': backend,
      '/static': backend,
      '/dev-audio': backend,
    },
  },
})
