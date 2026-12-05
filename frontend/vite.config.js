import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['apple-touch-icon.png', 'favicon.png', 'banner.jpg', 'icone-192.png', 'icone-512.png', 'icone-maskable-512.png'],
      manifest: {
        name: 'EstoqPrev — Prevenção de Perdas',
        short_name: 'EstoqPrev',
        description: 'Gestão de Estoque e Prevenção de Perdas',
        lang: 'pt-BR',
        start_url: '/',
        display: 'standalone',
        background_color: '#0a0a0a',
        theme_color: '#0a0a0a',
        icons: [
          { src: 'icone-192.png', sizes: '192x192', type: 'image/png' },
          { src: 'icone-512.png', sizes: '512x512', type: 'image/png' },
          { src: 'icone-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: { navigateFallbackDenylist: [/^\/api/], importScripts: ['push-sw.js'] },
    }),
  ],
  server: { proxy: { '/api': { target: 'http://localhost:8000', ws: true } } },
  preview: { proxy: { '/api': { target: 'http://localhost:8000', ws: true } } },
  test: { environment: 'jsdom', globals: true, setupFiles: './src/setupTests.js' },
})
