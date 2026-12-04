import { resolve } from 'node:path';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

const api = process.env.TT_API ?? 'http://127.0.0.1:8000';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@trekker-tracker/ui': resolve(__dirname, '../../packages/ui/src'),
      // One React copy for the app and the design-system components.
      react: resolve(__dirname, 'node_modules/react'),
      'react-dom': resolve(__dirname, 'node_modules/react-dom'),
    },
  },
  server: {
    proxy: { '/app': { target: api, ws: true }, '/api': api, '/health': api, '/media': api },
    fs: { allow: [resolve(__dirname, '../..')] },
  },
  build: {
    rollupOptions: {
      input: {
        dashboard: resolve(__dirname, 'index.html'),
        checkpoint: resolve(__dirname, 'checkpoint.html'),
        tracker: resolve(__dirname, 'tracker.html'),
        pilot: resolve(__dirname, 'pilot.html'),
        company: resolve(__dirname, 'company.html'),
        authority: resolve(__dirname, 'authority.html'),
        admin: resolve(__dirname, 'admin.html'),
      },
    },
  },
});
