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
const staticTypes = ['document', 'font', 'image', 'script', 'stylesheet']

async function checkStorage(page) {
  assert.deepEqual(await page.context().storageState({ indexedDB: true }), { cookies: [], origins: [] })
  assert.equal(await page.evaluate(() => sessionStorage.length), 0)
  assert.deepEqual(await page.evaluate(() => caches.keys()), [])
}

for (const mobile of [false, true]) {
  test(mobile ? 'Small screen, reduced motion and no WebGL' : 'Desktop with 3D animation', async t => {
    const page = await browser.newPage({
      viewport: mobile ? { width: 320, height: 640 } : { width: 1280, height: 720 },
      reducedMotion: mobile ? 'reduce' : 'no-preference',
    })
    t.after(() => page.close())
    const base = server.resolvedUrls.local[0]
    const errors = []
    const requests = []
    // Refuse unexpected traffic before it leaves the browser. Also surface
    // CSP violations, which Chrome can block before a request is made.
    await page.route('**/*', route => {
      const request = route.request()
      const url = request.url()
      requests.push(url)
      const staticAsset = staticTypes.includes(request.resourceType()) || url === base + 'icon.svg'
      if (staticAsset && url.startsWith(base) && !new URL(url).search && request.method() === 'GET') {
        return route.continue()
      }
      errors.push(`Unexpected request: ${request.method()} ${url}`)
      return route.abort()
    })
    page.on('console', message => {
      if (message.type() === 'error') errors.push(message.text())
    })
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

    await page.goto(base)
    await page.evaluate(() => document.fonts.ready)
    const policy = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content')
    assert.match(policy, /connect-src 'none'/)
    assert.equal(await page.locator('meta[name=referrer]').getAttribute('content'), 'no-referrer')
    const fallback = page.locator('#stack img')
    if (mobile) {
      assert.ok(!await page.evaluate(() => window.webglAttempted))
      assert.ok(await fallback.isVisible())
      assert.ok(await fallback.evaluate(img => img.naturalWidth > 0))
    } else {
      await page.locator('#stack.ready').waitFor()
    }
    const download = page.getByRole('link', { name: 'Download for Windows' })
    assert.equal(await download.getAttribute('href'),
      `${releases}/download/v${pkg.version}/BorrowSpace-${pkg.version}-windows-x64.zip`)

    const free = () => page.locator('#simulation .meter strong').allTextContents()
    const checkWidth = async () => assert.ok(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      'Page must fit the viewport without horizontal scrolling',
    )
    await checkWidth()
    assert.deepEqual(await free(), original)
    const initialRequests = requests.length
    for (const [button, status, expected] of [
      ['Try a move', '24 GB moved', moved],
      ['Restore', 'Files restored', original],
    ]) {
      await page.getByRole('button', { name: button }).click()
      // Reduced motion must reach the result immediately.
      if (!mobile) await page.getByText(status, { exact: true }).waitFor()
      assert.equal(await page.locator('#status').textContent(), status)
      assert.deepEqual(await free(), expected)
      await checkStorage(page)
      await checkWidth()
    }

    if (mobile) {
      // With motion enabled, WebGL is unavailable. Keep the fallback
      // and avoid requesting the 3D bundle in either case.
      await page.emulateMedia({ reducedMotion: 'no-preference' })
      await page.waitForFunction(() => window.webglAttempted)
      assert.ok(await fallback.isVisible())
      assert.ok(!requests.some(url => url.includes('/sculpture-')))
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
    // Chrome can revalidate the favicon on hash navigation with routing enabled.
    assert.deepEqual(requests.slice(initialRequests).filter(url => url !== base + 'icon.svg'), [])
    await checkStorage(page)
    assert.deepEqual(errors, [])
  })
}
