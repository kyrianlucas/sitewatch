import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const backend = process.env.BACKEND_URL ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react()],
  // Keep the Vite cache somewhere the non-root user may write
  cacheDir: '/tmp/vite-cache',
  server: {
    port: 5173,
    strictPort: true,
    // Windows does not tell Docker when a file changes, so Vite has to check
    watch: { usePolling: true, interval: 500 },
    // Pass API calls on to the backend, so the browser only sees one address
    proxy: {
      '/api': { target: backend, ws: true },
    },
  },
})
