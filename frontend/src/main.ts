import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import router from './router'
import { applyColorTokens } from './styles/tokens'
import './styles/base.css'

applyColorTokens()

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.mount('#app')
