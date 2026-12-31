import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

function validateApiUrl(mode: string) {
  const value = loadEnv(mode, process.cwd()).VITE_API_URL?.trim();
  const message = 'Set VITE_API_URL to the absolute Render HTTPS URL ending in /api/v1 before building.';
  if (!value) throw new Error(message);
  const url = new URL(value);
  if (url.protocol !== 'https:' || url.pathname.replace(/\/+$/, '') !== '/api/v1'
      || url.search || url.hash || url.username || url.password) {
    throw new Error(message);
  }
}

export default defineConfig({
  plugins: [react(), {
    name: 'validate-api-url',
    apply: 'build',
    configResolved: ({ mode }) => validateApiUrl(mode),
  }],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 5173,
    host: '0.0.0.0',
    allowedHosts: true,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/docs': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
});
