import { createApp } from 'vue'

import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'

import App from './App.vue'
import { installTheme } from './composables/useTheme'
import router from './router'
import './styles/index.css'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'

const disposeTheme = installTheme()
if (import.meta.hot) import.meta.hot.dispose(disposeTheme)

const app = createApp(App)

app.use(ElementPlus)
app.use(router)

app.mount('#app')
