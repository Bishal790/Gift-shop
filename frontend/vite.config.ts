import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

const isLoopbackApi = (value: string) => /^(?:(?:https?:)?\/\/)?(?:localhost|127(?:\.\d{1,3}){3}|\[::1\])(?::\d+)?(?:\/|$)/i.test(value.trim())

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, '.', '')
  const apiBase = (env.VITE_API_BASE_URL || '').trim()
  if (command === 'build' && isLoopbackApi(apiBase)) {
    throw new Error('VITE_API_BASE_URL cannot target localhost in a production build')
  }
  const backend = env.VITE_DEV_API_PROXY_TARGET || 'http://127.0.0.1:8000'
  return {
    plugins: [react()],
    server: {
      host: '127.0.0.1',
      port: 5173,
      proxy: {
        '/api': { target: backend, changeOrigin: true },
        '/media': { target: backend, changeOrigin: true },
      },
    },
  }
})
