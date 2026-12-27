import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The server only accepts requests that come from its own page, so the proxy sends its address as the origin.
const target = 'http://127.0.0.1:8000'
const headers = { origin: target }

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/api': { target, changeOrigin: true, headers },
      '/ws': { target, changeOrigin: true, ws: true, headers },
    },
  },
  build: { chunkSizeWarningLimit: 900 },
})
