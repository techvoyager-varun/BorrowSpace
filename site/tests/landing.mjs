import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { chromium } from 'playwright-core'
import { preview } from 'vite'
import pkg from '../package.json' with { type: 'json' }

// Exercise the exact dist/ artifact published to GitHub Pages.
let server, browser
before(async () => {
  server = await preview({
    base: '/BorrowSpace/',
    appType: 'mpa',
    preview: { host: '127.0.0.1', port: 0 },
  })
  browser = await chromium.launch({ channel: 'chrome', args: ['--use-angle=swiftshader'] })
})
after(async () => {
  await Promise.all([browser?.close(), server?.close()])
})

const releases = 'https://github.com/techvoyager-varun/BorrowSpace/releases'
const original = ['6 GB free', '12 GB free', '12 GB free']
const moved = ['30 GB free', '0 GB free', '0 GB free']

for (const mobile of [false, true]) {
  test(mobile ? 'Small screen, reduced motion and no WebGL' : 'Desktop with 3D animation', async t => {
    const page = await browser.newPage({
      viewport: mobile ? { width: 320, height: 640 } : { width: 1280, height: 720 },
      reducedMotion: mobile ? 'reduce' : 'no-preference',
    })
    t.after(() => page.close())
    page.setDefaultTimeout(10000)
    const errors = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('response', response => {
      if (response.status() >= 400) errors.push(response.url())
    })
    if (mobile) {
      await page.addInitScript(() => {
        const getContext = HTMLCanvasElement.prototype.getContext
        HTMLCanvasElement.prototype.getContext = function (type, ...args) {
          if (type !== 'webgl2') return getContext.call(this, type, ...args)
          window.webglAttempted = true
          return null
        }
      })
    }

    await page.goto(server.resolvedUrls.local[0])
    await page.evaluate(() => document.fonts.ready)
    if (mobile) {
      await page.waitForFunction(() => window.webglAttempted)
      const fallback = page.locator('#stack img')
      assert.ok(await fallback.isVisible())
      assert.ok(await fallback.evaluate(img => img.naturalWidth > 0))
    } else {
      await page.locator('#stack.ready').waitFor()
    }
    const download = page.getByRole('link', { name: 'Download for Windows' })
    assert.equal(await download.getAttribute('href'),
      `${releases}/latest/download/BorrowSpace-${pkg.version}-windows-x64.zip`)

    const free = () => page.locator('#simulation .meter strong').allTextContents()
    const checkWidth = async () => assert.ok(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      'Page must fit the viewport without horizontal scrolling',
    )
    await checkWidth()
    assert.deepEqual(await free(), original)
    for (const [button, status, expected] of [
      ['Try a move', '24 GB moved', moved],
      ['Restore', 'Files restored', original],
    ]) {
      await page.getByRole('button', { name: button }).click()
      // Reduced motion must reach the result immediately.
      if (!mobile) await page.getByText(status, { exact: true }).waitFor()
      assert.equal(await page.locator('#status').textContent(), status)
      assert.deepEqual(await free(), expected)
      await checkWidth()
    }

    await page.getByRole('link', { name: 'FAQ' }).click()
    await page.waitForURL('**/BorrowSpace/#faq')
    const questions = page.locator('#faq details')
    assert.ok(await questions.count() > 0)
    for (const question of await questions.all()) {
      await question.locator('summary').click()
      assert.ok(await question.locator('p').first().isVisible())
    }
    await checkWidth()
    assert.deepEqual(errors, [])
  })
}
