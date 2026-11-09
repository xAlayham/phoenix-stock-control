/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    // The browser calls /api/... on the Vite dev server, which forwards it to
    // FastAPI. Same origin for the browser, so the backend needs no CORS setup.
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    // Whole-app tests that type and open dialogs: generous for a busy laptop or CI runner.
    testTimeout: 15_000,
  },
})
