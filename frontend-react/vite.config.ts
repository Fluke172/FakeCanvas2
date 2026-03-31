import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { default as monacoEditorPlugin } from 'vite-plugin-monaco-editor'

export default defineConfig({
  plugins: [
    react(),
    (monacoEditorPlugin as any).default({})
  ],
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8090',
        changeOrigin: true,
        secure: false,
        ws: true,
      },
    },
  },
})
