import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// 后端地址。端口被别的项目占着时用 VITE_API_TARGET 临时指走，不用改文件。
const apiTarget = process.env.VITE_API_TARGET || 'http://127.0.0.1:8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      // 前端只认 /api 前缀，开发期由 Vite 转给后端
      '/api': {
        target: apiTarget,
        changeOrigin: true,
      },
      // 管理员传的商品图走同一个后端，开发期也要转，否则图片全是 404
      '/uploads': {
        target: apiTarget,
        changeOrigin: true,
      },
    },
  },
})
