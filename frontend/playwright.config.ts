import { defineConfig } from '@playwright/test'

const baseURL = 'http://127.0.0.1:8100'

export default defineConfig({
  testDir: './e2e',
  outputDir: './test-results/playwright',
  use: {
    baseURL,
    browserName: 'chromium',
    launchOptions: {
      args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
    },
  },
  webServer: {
    command: 'npm run build && cd ../backend && uv run python manage.py runserver 127.0.0.1:8100 --noreload',
    url: baseURL,
    reuseExistingServer: !process.env.CI,
    timeout: 60000,
  },
})
