import react from '@astrojs/react';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'astro/config';

export default defineConfig({
  // GitHub Pages serves the site under the repository name; everywhere else it sits at the root.
  base: process.env.SITE_BASE ?? '/',
  integrations: [react()],
  devToolbar: { enabled: false },
  // Three.js is large but loads lazily, on the home page only.
  vite: { plugins: [tailwindcss()], build: { chunkSizeWarningLimit: 800 } },
});
