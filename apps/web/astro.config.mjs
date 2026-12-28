import react from '@astrojs/react';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'astro/config';

export default defineConfig({
  integrations: [react()],
  devToolbar: { enabled: false },
  // Three.js is large but loads lazily, on the home page only.
  vite: { plugins: [tailwindcss()], build: { chunkSizeWarningLimit: 800 } },
});
