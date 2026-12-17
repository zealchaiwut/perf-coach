// Playwright smoke: /v2/training/plan must render with no console errors and
// no "could not load" text. Needs a running server + authenticated storageState
// (E2E_BASE_URL, E2E_STORAGE_STATE). Issue #2078.
const { test, expect } = require('@playwright/test');

test('training plan page loads without errors', async ({ page }) => {
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(String(e)));
  await page.goto('/v2/training/plan');
  await page.waitForLoadState('networkidle');
  await expect(page.locator('body')).not.toContainText(/could not load/i);
  await expect(page.locator('body')).not.toContainText(/is not defined/i);
  expect(errors).toEqual([]);
});
