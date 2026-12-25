import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // The oldest browsers that SRS 2.4 asks for
  build: { target: ['chrome110', 'edge110', 'firefox105', 'safari16'] },
  server: {
    port: 5173,
    strictPort: true,
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
