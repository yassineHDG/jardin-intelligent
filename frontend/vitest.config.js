import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'
export default defineConfig({plugins:[vue()],test:{environment:'happy-dom',pool:'threads',maxWorkers:1,minWorkers:1,include:['tests/**/*.test.js']}})
