import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Mismo host que el backend (127.0.0.1:8765) para que el CORS de localhost sea predecible.
    host: '127.0.0.1',
    port: 5173,
  },
})
