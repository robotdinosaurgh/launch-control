import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The compiled files are committed to ../static (D-035), so start.bat needs no Node. File names are fixed: the
// server sends no-store, so a changed file never needs a new name, and it serves only these five files.
// The calendar is a separate pair, loaded when that page is first opened.
// licenses.md carries the licence notices of the packages compiled into app.js.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: '../static',
    emptyOutDir: true,
    modulePreload: { polyfill: false },
    license: { fileName: 'licenses.md' },
    rolldownOptions: {
      output: { entryFileNames: 'app.js', chunkFileNames: '[name].js', assetFileNames: f => (f.names[0] === 'calendar.css' ? 'calendar' : 'app') + '[extname]' },
    },
  },
})
