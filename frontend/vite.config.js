import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The dashboard talks to FastAPI on :8000; the proxy keeps the browser on one origin.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
      '/health': { target: 'http://localhost:8000', changeOrigin: true },
    },
  },
})
