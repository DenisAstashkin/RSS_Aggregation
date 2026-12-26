import { defineConfig } from 'vite';
import { resolve } from 'path';
import fs from 'fs';

// Автоматически собираем все .html файлы из текущей папки
const htmlFiles = fs.readdirSync(__dirname)
  .filter((file) => file.endsWith('.html'))
  .reduce((acc, file) => {
    const name = file.replace(/\.html$/, '');
    acc[name] = resolve(__dirname, file);
    return acc;
  }, {});

export default defineConfig({
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
  plugins: [{
    name: 'ship-classic-scripts',
    generateBundle() {
      for (const name of fs.readdirSync(resolve(__dirname, 'js')).filter(p => p.endsWith('.js'))) {
        this.emitFile({ type: 'asset', fileName: 'js/' + name,
          source: fs.readFileSync(resolve(__dirname, 'js', name), 'utf8') });
      }
    },
  }],
  build: {
    rollupOptions: {
      input: htmlFiles,
    },
  },
});
