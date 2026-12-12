import { expect, test } from '@playwright/test'

// Opt-in: E2E_BASE_URL=https://lab-speak.web.app npx playwright test live
test('deployed app serves the SPA and the API through Hosting', async ({ page, request }) => {
  const health = await request.get('/api/v1/health/')
  expect(health.status()).toBe(200)
  expect(await health.json()).toEqual({ status: 'ok' })

  await page.goto('/words')
  await expect(page.getByRole('heading', { name: 'Words' })).toBeVisible()
  await expect(page.getByText(/^\d+ words?$/)).toBeVisible()
})
