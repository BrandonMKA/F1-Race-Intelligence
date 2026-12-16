import buildBudget from './buildBudget.mjs';
import reviewPlugin from './reviewPlugin.mjs';
import localReplayPlugin from './localReplayPlugin.mjs';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// https://vite.dev/config/
export default defineConfig({
  plugins: [buildBudget(), reviewPlugin(), localReplayPlugin(), react()],
  base: './',
});
