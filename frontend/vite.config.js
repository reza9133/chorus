import { defineConfig } from 'vite';
import { resolve } from 'node:path';
import { readdirSync } from 'node:fs';

// Every *.html in the project root is a page of the multi-page site.
const pages = Object.fromEntries(
  readdirSync(__dirname).filter((f) => f.endsWith('.html')).map((f) => [f.replace('.html', ''), resolve(__dirname, f)]),
);

export default defineConfig(({ mode }) => ({
  base: './',
  build: { rollupOptions: { input: pages }, chunkSizeWarningLimit: 1500, target: 'es2022' },
  resolve: {
    alias: mode === 'demo' ? [{ find: /^(\.\/|\.\.\/)chain\.js$/, replacement: resolve(__dirname, 'src/demo/mockchain.js') }] : [],
  },
  server: { host: true },
}));
