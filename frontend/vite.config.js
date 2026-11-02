import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    proxy: {
      '/api': 'http://127.0.0.1:8000',
      '^/auth(?:/|$)': 'http://127.0.0.1:8000',
      '/admin': 'http://127.0.0.1:8000',
      '/court': 'http://127.0.0.1:8000',
      '/helpdesk': 'http://127.0.0.1:8000',
    },
  },
})
