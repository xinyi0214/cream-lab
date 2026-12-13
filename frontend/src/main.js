import { createApp } from 'vue'
import { createPinia } from 'pinia'
import './styles/tokens.css'
import './styles/base.css'
import CustomerApp from './App.vue'
import { isAdminPath } from './appForPath'

const pinia = createPinia()

/** 后台按路径动态加载，顾客端首屏不下载任何后台代码。 */
async function boot() {
  if (isAdminPath(window.location.pathname)) {
    const { default: AdminApp } = await import('./admin/AdminApp.vue')
    createApp(AdminApp).use(pinia).mount('#app')
  } else {
    createApp(CustomerApp).use(pinia).mount('#app')
  }
}

boot()
