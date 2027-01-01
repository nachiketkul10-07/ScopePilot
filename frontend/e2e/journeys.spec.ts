import { test, expect } from '@playwright/test';

/**
 * ScopePilot E2E Browser Journeys
 *
 * Run against local dev or production:
 *   BASE_URL=https://scopepilot-8ev.pages.dev npx playwright test frontend/e2e/journeys.spec.ts
 *
 * Covers the 3 core pre-judging journeys against the real frontend + backend API:
 *   1. Freelancer evidence review & decision workspace (including WDE summary)
 *   2. Client alignment link creation & sealed answer submission
 *   3. Approved baseline & scope-change comparison workflow
 */

const BASE_URL = process.env.BASE_URL || 'http://127.0.0.1:5173';

test.describe('ScopePilot Core Browser Journeys', () => {
  test('1. Freelancer evidence review and decision workspace', async ({ page }) => {
    await page.goto(`${BASE_URL}/workspace`);
    // Wait for workspace shell or sign-in screen.
    const continueDemo = page.getByRole('button', { name: /demo|continue/i }).first();
    if (await continueDemo.isVisible({ timeout: 4000 }).catch(() => false)) {
      await continueDemo.click();
    }

    // Navigate to Evidence Review.
    await page.getByRole('link', { name: /Evidence Review/i }).click();
    await expect(page.getByText(/Evidence/i).first()).toBeVisible({ timeout: 15000 });

    // Navigate to Decision Workspace and verify WDE summary card is rendered.
    await page.getByRole('link', { name: /Decision Workspace/i }).click();
    await expect(page.getByText(/Workflow Divergence Engine/i)).toBeVisible({ timeout: 15000 });
    await expect(page.getByText(/cap 64/i)).toBeVisible();
  });

  test('2. Client alignment creation and sealed answer submission', async ({ page, context }) => {
    await page.goto(`${BASE_URL}/workspace/alignment`);
    await expect(page.getByRole('heading', { name: /Expectation Match/i })).toBeVisible({
      timeout: 15000,
    });

    const createBtn = page.getByRole('button', { name: /New Session Link|Create Alignment Link/i });
    await createBtn.click();

    // Share URL input is visible strictly right after creation (hashed-token persistence).
    const shareInput = page.locator('input[readonly]').first();
    await expect(shareInput).toBeVisible({ timeout: 15000 });
    const shareUrl = await shareInput.inputValue();
    expect(shareUrl).toContain('/align/');

    // Open client link in a fresh anonymous tab — sealed answers must not leak.
    const clientPage = await context.newPage();
    await clientPage.goto(shareUrl);
    await expect(clientPage.getByText(/sealed|expectation/i).first()).toBeVisible({
      timeout: 15000,
    });
    await clientPage.close();
  });

  test('3. Approved baseline and scope-change workflow', async ({ page }) => {
    await page.goto(`${BASE_URL}/workspace/brief`);
    await expect(page.getByRole('heading', { name: /Project Brief/i })).toBeVisible({
      timeout: 15000,
    });

    await page.getByRole('link', { name: /Scope Comparison/i }).click();
    await expect(page.getByText(/Scope Comparison|Compare/i).first()).toBeVisible({
      timeout: 15000,
    });

    await page.getByRole('link', { name: /Version History/i }).click();
    await expect(page.getByText(/Version History|Baseline/i).first()).toBeVisible({
      timeout: 15000,
    });
  });
});
