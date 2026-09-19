import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// Dashboard prica direktno sa backend cvorovima na portovima 8001-8003.
// CORS je enabled na backendu pa Vite proxy nije potreban.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: false,
  },
})
