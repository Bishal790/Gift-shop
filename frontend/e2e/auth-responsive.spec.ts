import { expect, test } from '@playwright/test'

const viewports = [320, 350, 375, 390, 430, 768, 1024, 1440]

test('Superadmin auth is standalone, usable, and fits requested viewports', async ({ page }) => {
  await page.goto('/admin/login')
  await expect(page.getByRole('heading', { name: 'Welcome back.' })).toBeVisible()
  await expect(page.locator('.topbar')).toHaveCount(0)
  await expect(page.locator('.footer')).toHaveCount(0)
  await expect(page.locator('.bottom-nav')).toHaveCount(0)

  for (const width of viewports) {
    await page.setViewportSize({ width, height: 760 })
    const signIn = page.getByRole('button', { name: 'Sign in' })
    await expect(signIn).toBeVisible()
    const box = await signIn.boundingBox()
    expect(box).not.toBeNull()
    expect(box!.y).toBeGreaterThanOrEqual(0)
    expect(box!.y + box!.height).toBeLessThanOrEqual(760)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    if (width <= 430) expect(box!.height).toBeGreaterThanOrEqual(44)
  }

  const email = page.getByLabel('Email address')
  const password = page.locator('.password-control input').first()
  await expect(email).toHaveAttribute('autocomplete', 'email')
  await expect(password).toHaveAttribute('autocomplete', 'current-password')
  await expect(page.getByLabel('Remember me')).toBeVisible()
  await password.fill('GiftStudio!2026')
  await page.getByRole('button', { name: 'Show password' }).click()
  await expect(password).toHaveAttribute('type', 'text')
  await page.getByRole('button', { name: 'Hide password' }).click()
  await expect(password).toHaveAttribute('type', 'password')
  await page.getByRole('link', { name: 'Forgot your password?' }).click()
  await expect(page).toHaveURL(/\/admin\/forgot-password$/)
  await expect(page.locator('.topbar')).toHaveCount(0)
  await expect(page.locator('.footer')).toHaveCount(0)
  await expect(page.locator('.bottom-nav')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Send reset code' })).toBeVisible()
  for (const width of viewports) {
    await page.setViewportSize({ width, height: 760 })
    await expect(page.getByRole('button', { name: 'Send reset code' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
})

test('Customer login keeps the storefront layout at requested viewports', async ({ page }) => {
  let refreshRequests = 0
  await page.route('**/auth/refresh', async route => {
    refreshRequests += 1
    await route.fulfill({ status: 401, contentType: 'application/json', body: JSON.stringify({ detail: 'No active session' }) })
  })
  await page.goto('/login')
  await expect(page.getByRole('heading', { name: 'Come on in.' })).toBeVisible()
  await expect(page.locator('.topbar')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Forgot your password?' })).toBeVisible()
  await expect.poll(() => refreshRequests).toBe(1)
  for (const width of viewports) {
    await page.setViewportSize({ width, height: 760 })
    await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
})
