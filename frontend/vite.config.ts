import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  // The promo site owns "/"; the workspace app is mounted under "/app".
  base: '/app/',
  plugins: [react()],
  server: {
    port: 5173,
    host: true,
    // Local dev mirrors Vercel's /api rewrite to the backend service.
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
})
