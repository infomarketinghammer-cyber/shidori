import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  // One .env at the project root is shared with the backend (only VITE_* reaches the browser)
  envDir: '..',
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // Proxy API calls to FastAPI during development
    proxy: {
      '/api': 'http://localhost:5001',
    },
  },
})
