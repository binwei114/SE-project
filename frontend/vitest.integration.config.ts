import { defineConfig } from 'vitest/config'
export default defineConfig({ test: { include: ['tests/integration/**/*.spec.ts'], environment: 'node', testTimeout: 15_000, env: { VITE_API_BASE_URL: process.env.API_TEST_BASE_URL ?? 'http://127.0.0.1:5175' } } })
