import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { readFileSync } from 'node:fs'

const lawyerDashboardHtml = readFileSync(
  new URL('./lawyer-dashboard.html', import.meta.url),
  'utf-8',
)

function lawyerDashboardRoute() {
  return {
    name: 'lawyer-dashboard-route',
    configureServer(server) {
      server.middlewares.use('/lawyer-dashboard.html', async (_request, response) => {
        const html = await server.transformIndexHtml(
          '/lawyer-dashboard.html',
          lawyerDashboardHtml,
        )
        response.statusCode = 200
        response.setHeader('Content-Type', 'text/html; charset=utf-8')
        response.end(html)
      })
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), lawyerDashboardRoute()],
  build: {
    rollupOptions: {
      input: {
        main: new URL('./index.html', import.meta.url).pathname,
        lawyerDashboard: new URL('./lawyer-dashboard.html', import.meta.url).pathname,
      },
    },
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': 'http://127.0.0.1:8000',
      '^/auth(?:/|$)': 'http://127.0.0.1:8000',
      '/admin': 'http://127.0.0.1:8000',
      '/court': 'http://127.0.0.1:8000',
      '/helpdesk': 'http://127.0.0.1:8000',
      '^/lawyer(?:/|$)': 'http://127.0.0.1:8000',
    },
  },
  appType: 'spa',
})
