import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 默认代理到线上服务器，改代码时用手机/电脑浏览器直接测真实数据，无需上线。
// 若要连本机后端：set VITE_API_TARGET=http://127.0.0.1:8000
const API_TARGET = process.env.VITE_API_TARGET || 'http://154.222.31.241'

export default defineConfig({
  base: './',
  plugins: [vue()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    proxy: {
      // 统一请求层只走 /api 相对路径，开发期由 vite 代理到后端（D117）
      '/api': {
        target: API_TARGET,
        changeOrigin: true,
      },
      '/health': {
        target: API_TARGET,
        changeOrigin: true,
      },
    },
  },
})
