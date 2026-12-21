import '@fontsource-variable/bricolage-grotesque'
import '@fontsource/martian-mono/latin-500.css'
import '@fontsource/martian-mono/latin-700.css'

import { createApp } from 'vue'
import App from './App.vue'
import { router } from './router'
import { installToast } from './composables/toast'

const app = createApp(App)
app.use(router)
app.use(installToast)
app.mount('#app')
