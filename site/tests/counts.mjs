import assert from 'node:assert/strict'
import { readFile, readdir } from 'node:fs/promises'
import { after, before, test } from 'node:test'
import { chromium } from 'playwright-core'
import { build } from 'vite'
import pkg from '../package.json' with { type: 'json' }
import { sourceBucket } from '../src/counts.js'
import { counterOrigin, siteConfig } from '../vite.config.js'

const project = 'https://techvoyager-varun.github.io/BorrowSpace/'
const collector = counterOrigin || 'https://counter.invalid'
const endpoint = collector + '/v1/count'
const preference = 'borrowspace:counts:consent'
const daily = 'borrowspace:counts:day'
const version = pkg.version
let browser, fixture

before(async () => {
  if (counterOrigin) {
    // Use the exact built page and JS, with every browser request intercepted.
    fixture = new Map([['index.html', await readFile('dist/index.html', 'utf8')]])
    for (const name of await readdir('dist/assets')) {
      fixture.set('assets/' + name, await readFile('dist/assets/' + name))
    }
  } else {
    // Keep testing the client against an offline sink even when disabled.
    const { output } = await build({
      ...siteConfig(collector), configFile: false, base: './', logLevel: 'silent',
      build: { write: false, copyPublicDir: false },
    })
    fixture = new Map(output.map(item => [item.fileName, item.code ?? item.source]))
  }
  browser = await chromium.launch({ channel: 'chrome' })
})
after(async () => browser?.close())

// Every browser request, including the document, is fulfilled in memory or
// aborted. Never contact Pages, GitHub downloads or a deployed counter.
async function open(t, { url = project, referer, signal, saved, redirect = false } = {}) {
  const context = await browser.newContext({
    reducedMotion: 'reduce', serviceWorkers: 'block', viewport: { width: 320, height: 640 },
  })
  t.after(() => context.close())
  const posts = []
  const unexpected = []
  const downloads = []
  const site = new URL(url).origin
  await context.route('**/*', async route => {
    const req = route.request()
    const target = new URL(req.url())
    if (req.url() === endpoint && req.method() === 'POST') {
      posts.push({ headers: await req.allHeaders(), body: req.postData() })
      const headers = { 'access-control-allow-origin': site }
      if (redirect) {
        return route.fulfill({ status: 307, headers: { ...headers, location: collector + '/unexpected' } })
      }
      return route.fulfill({ status: 204, headers })
    }
    if (req.url().startsWith('https://github.com/') && req.isNavigationRequest()) {
      downloads.push(req.url())
      return route.fulfill({ status: 204 })
    }
    if (target.origin === site && req.method() === 'GET') {
      if (req.resourceType() === 'document') {
        const body = fixture.get('index.html').replace('BORROWSPACE_RELEASE_HASHES', Array(4).fill('0'.repeat(64)).join(','))
        return route.fulfill({ contentType: 'text/html; charset=utf-8', body })
      }
      const file = target.pathname.split('/BorrowSpace/').at(-1)
      if (fixture.has(file)) {
        const type = { js: 'text/javascript', css: 'text/css', woff2: 'font/woff2' }[file.split('.').at(-1)]
        return route.fulfill({ contentType: type, body: Buffer.from(fixture.get(file)) })
      }
      if (/^[a-z-]+\.(svg|webp)$/.test(file)) return route.fulfill({ path: 'public/' + file })
    }
    unexpected.push(req.url())
    return route.abort()
  })
  t.after(() => assert.deepEqual(unexpected, []))
  await context.addInitScript(({ signal, preference, saved }) => {
    // Model browser privacy settings only in the intercepted fixture.
    if (signal !== 'automation') Object.defineProperty(navigator, 'webdriver', { value: false })
    if (signal === 'dnt') Object.defineProperty(navigator, 'doNotTrack', { value: '1' })
    if (signal === 'gpc') Object.defineProperty(navigator, 'globalPrivacyControl', { value: true })
    if (signal === 'no-locks') Object.defineProperty(navigator, 'locks', { value: undefined })
    if (saved) localStorage.setItem(preference, saved)
    if (signal === 'read-only') Storage.prototype.setItem = () => { throw new Error('Quota exceeded') }
    window.storageReads = 0
    const store = localStorage
    Object.defineProperty(window, 'localStorage', { get() {
      window.storageReads++
      if (signal === 'no-storage') throw new Error('Storage unavailable')
      return store
    } })
    const send = window.fetch
    window.pending = []
    window.options = []
    window.fetch = (url, options) => {
      window.options.push(options)
      const result = send(url, options)
      window.pending.push(result.catch(() => undefined))
      return result
    }
  }, { signal, preference, saved })
  const page = await context.newPage()
  await page.goto(url, { referer })
  const toggle = page.getByRole('switch', { name: 'Share anonymous counts' })
  const state = () => page.evaluate(() => ({ ...localStorage }))
  const flush = async (tab = page) => {
    await tab.evaluate(async key => {
      // Queue behind any pending count, then await the intercepted request.
      await navigator.locks?.request(key, () => {})
      await Promise.all(window.pending)
    }, daily)
    return posts.map(post => JSON.parse(post.body))
  }
  return { context, page, toggle, posts, downloads, flush, state }
}

test('only known source categories survive, never raw domains, paths or parameters', () => {
  for (const [input, expected] of [
    ['', 'direct'], ['https://github.com/user?private=1', 'github'], ['https://t.co/a', 'x'],
    ['https://mobile.twitter.com', 'x'], ['https://x.com', 'x'], ['https://old.reddit.com/', 'reddit'],
    ['https://www.linkedin.com/in/name', 'linkedin'], ['https://www.google.co.in?q=something', 'search'],
    ['https://www.bing.com/', 'search'], ['https://duckduckgo.com', 'search'],
    ['https://docs.google.com', 'other'],
    ['https://notgithub.com', 'other'], ['https://x.com.example.org/', 'other'],
    ['https://example.com?utm_source=github', 'other'], ['invalid', 'other'], ['file:///tmp/test', 'other'],
  ]) assert.equal(sourceBucket(input), expected, input)
})

test('the counter URL is a compile-time HTTPS origin with no path, query or CSP directives', () => {
  for (const origin of ['http://example.com', 'https://example.com/', 'https://example.com/?q=x',
    'https://example.com; img-src *', 'https://user@example.com']) assert.throws(() => siteConfig(origin))
  assert.equal(siteConfig('').define.__COUNTER_URL__, '""')
})

test('switch starts off, scripted clicks do nothing and the checker stays fully local after consent', async t => {
  const { page, toggle, flush, state } = await open(t)
  assert.ok(await toggle.isVisible())
  assert.equal(await toggle.getAttribute('aria-checked'), 'false')
  assert.match(await page.locator('#counts-help').textContent(), /country estimated by Cloudflare/)
  const disclosure = await page.locator('#counts-info').textContent()
  assert.match(disclosure, /Cloudflare receives the request, including your IP address/)
  assert.match(disclosure, /only daily totals for up to 400 days/)
  assert.match(disclosure, /never stores your IP address or the original referring URL/)
  for (const width of [1280, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 720 })
    assert.ok(await page.evaluate(() => {
      const label = document.querySelector('#counts-label').getBoundingClientRect()
      const button = document.querySelector('#counts button').getBoundingClientRect()
      const packages = document.querySelector('.packages').getBoundingClientRect()
      return document.documentElement.scrollWidth <= innerWidth && label.right < button.left &&
        button.right <= innerWidth && button.bottom < packages.top
    }), 'Keep the switch visible above the downloads at ' + width + 'px')
  }
  const policy = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content')
  assert.deepEqual(policy.match(/connect-src [^;]+/g), ['connect-src ' + endpoint])
  await page.locator('.demo').click()
  await toggle.evaluate(node => node.click())
  await page.locator('.download').click()
  assert.deepEqual(await state(), {})
  assert.deepEqual(await flush(), [])
  await toggle.press('Space')
  assert.equal(await toggle.getAttribute('aria-checked'), 'true')
  await page.locator('.download').evaluate(node => node.click())
  await page.evaluate(() => document.querySelector('main').dispatchEvent(new MouseEvent('click', { bubbles: true })))
  const [picker] = await Promise.all([
    page.waitForEvent('filechooser'), page.getByRole('button', { name: 'Check my download' }).click(),
  ])
  await picker.setFiles({ name: 'personal.txt', mimeType: 'text/plain', buffer: Buffer.from('private') })
  await page.locator('#verify output[data-result="error"]').waitFor()
  assert.deepEqual(await state(), { [preference]: 'on' })
  assert.deepEqual(await flush(), [])
})

test('first package click combines visit and conversion, with one click per package per UTC day', async t => {
  const { page, toggle, flush, state, posts, downloads } = await open(t, {
    url: project + '?utm_source=secret#downloads', referer: 'https://github.com/user/private?key=private',
  })
  await page.clock.setFixedTime(new Date('2027-01-01T23:59:59Z'))
  await toggle.click()
  await page.locator('.download svg').click()
  assert.equal((await flush()).length, 1)
  // Keep the original referral bucket even after returning from somewhere else.
  await page.goto(project, { referer: 'https://www.reddit.com/private' })
  for (const link of await page.locator('.packages a').all()) await link.click()
  assert.equal(downloads.length, 5)
  const platforms = ['setup', 'portable', 'mac', 'linux']
  const expected = platforms.map((platform, i) => ({
    event: 'download', source: 'github', platform, version, firstVisit: i === 0, firstDownload: i === 0,
  }))
  assert.deepEqual(await flush(), expected)
  assert.deepEqual(await state(), {
    [preference]: 'on',
    [daily]: JSON.stringify({ day: '2027-01-01', source: 'github', platforms }),
  })
  for (const { headers, body } of posts) {
    assert.equal(headers.origin, new URL(project).origin)
    assert.equal(headers['content-type'], 'text/plain;charset=UTF-8')
    assert.equal(headers.referer, undefined)
    assert.equal(headers.cookie, undefined)
    assert.ok(Buffer.byteLength(body) <= 256)
  }
  const options = await page.evaluate(() => window.options)
  assert.equal(options.length, 3)
  for (const [i, entry] of options.entries()) {
    assert.deepEqual(entry, {
      method: 'POST', mode: 'cors', credentials: 'omit', referrerPolicy: 'no-referrer',
      keepalive: true, redirect: 'error', headers: { 'Content-Type': 'text/plain;charset=UTF-8' },
      body: posts[i + 1].body,
    })
  }
  await page.clock.setFixedTime(new Date('2027-01-02T00:00:01Z'))
  await page.goto(project + '?utm_source=x', { referer: 'https://www.reddit.com/private' })
  assert.deepEqual(await flush(), expected)
  await page.locator('.demo').click()
  await page.locator('.demo').click()
  await page.locator('.download').press('Enter')
  const events = await flush()
  assert.equal(events.length, 6)
  assert.deepEqual(events[4], { event: 'visit', source: 'reddit', platform: 'none', version,
    firstVisit: true, firstDownload: false })
  assert.deepEqual(events[5], { ...expected[0], source: 'reddit', firstVisit: false })
})

test('opt-out clears daily data and #exclude-me persists until an explicit opt-in', async t => {
  const { page, toggle, flush, state } = await open(t)
  await toggle.click()
  await page.locator('.demo').click()
  assert.equal((await flush()).length, 1)
  await page.goto(project + '#exclude-me')
  await page.locator('#counts button[aria-checked=false]').waitFor()
  assert.deepEqual(await state(), { [preference]: 'off' })
  await page.goto(project)
  await page.reload()
  await page.locator('.download').click()
  assert.equal((await flush()).length, 1)
  await toggle.click()
  await page.locator('.download').click()
  assert.equal((await flush()).length, 2)
  await toggle.click()
  assert.deepEqual(await state(), { [preference]: 'off' })
  await page.locator('.demo').click()
  assert.equal((await flush()).length, 2)
})

test('opening #exclude-me starts excluded and honors a later opt-in from another tab', async t => {
  const { context, page, flush, state } = await open(t, { url: project + '#exclude-me' })
  assert.deepEqual(await state(), { [preference]: 'off' })
  assert.equal(page.url(), project)
  await page.locator('.download').click()
  assert.deepEqual(await flush(), [])
  const second = await context.newPage()
  await second.goto(project)
  await second.getByRole('switch').click()
  await page.locator('#counts button[aria-checked=true]').waitFor()
  await page.locator('.demo').click()
  assert.equal((await flush()).length, 1)
})

test('#exclude-me revokes old consent even when a browser privacy signal is active', async t => {
  const { page, flush, state } = await open(t, {
    url: project + '#exclude-me', saved: 'on', signal: 'gpc',
  })
  assert.ok(await page.locator('#counts').isHidden())
  assert.deepEqual(await state(), { [preference]: 'off' })
  await page.locator('.download').click()
  assert.deepEqual(await flush(), [])
})

for (const [name, options] of [
  ['DNT', { signal: 'dnt' }], ['GPC', { signal: 'gpc' }], ['WebDriver', { signal: 'automation' }],
  ['another origin', { url: 'https://preview.invalid/BorrowSpace/' }],
  ['local preview', { url: 'http://localhost:4173/BorrowSpace/' }],
  ['another path', { url: project + 'index.html' }],
]) {
  test(name + ' blocks reporting and storage access, even with a remembered opt-in', async t => {
    const { page, flush } = await open(t, { ...options, saved: 'on' })
    assert.ok(await page.locator('#counts').isHidden())
    await page.locator('.demo').click()
    await page.locator('.download').click()
    assert.deepEqual(await flush(), [])
    assert.equal(await page.evaluate(() => window.storageReads), 0)
  })
}

test('blocked local storage fails closed without blocking downloads', async t => {
  const { page, toggle, flush, downloads } = await open(t, { signal: 'no-storage' })
  assert.ok(await toggle.isDisabled())
  await page.locator('.download').click()
  assert.equal(downloads.length, 1)
  assert.deepEqual(await flush(), [])
})

test('failed storage writes prevent counting despite remembered consent', async t => {
  const { page, toggle, flush } = await open(t, { signal: 'read-only', saved: 'on' })
  await page.locator('.download').click()
  assert.deepEqual(await flush(), [])
  assert.ok(await toggle.isDisabled())
})

test('without Web Locks, count only exact official packages and never retry redirects', async t => {
  const { page, flush } = await open(t, { signal: 'no-locks', saved: 'on', redirect: true })
  const link = page.locator('.download')
  const real = await link.getAttribute('href')
  for (const url of [real + '?utm_source=secret', real + '#old', real.replace('setup.exe', 'other.exe'),
    real.replace('v' + version, 'v0.1.0')]) {
    await link.evaluate((node, next) => { node.href = next }, url)
    await link.click()
  }
  assert.deepEqual(await flush(), [])
  await link.evaluate((node, next) => { node.href = next }, real)
  await link.click()
  await link.click()
  assert.deepEqual(await flush(), [{
    event: 'download', source: 'direct', platform: 'setup', version, firstVisit: true, firstDownload: true,
  }])
})

test('two tabs share daily flags and recheck consent after waiting on a Web Lock', async t => {
  const { page, context, flush, toggle } = await open(t)
  await toggle.click()
  const second = await context.newPage()
  await second.goto(project)
  await page.evaluate(key => new Promise(ready => {
    navigator.locks.request(key, () => new Promise(release => { window.release = release; ready() }))
  }), daily)
  await page.locator('.demo').click()
  await second.locator('.demo').click()
  await page.evaluate(() => window.release())
  await flush()
  assert.equal((await flush(second)).length, 1)
  await page.evaluate(key => new Promise(ready => {
    navigator.locks.request(key, () => new Promise(release => { window.release = release; ready() }))
  }), daily)
  await second.locator('.download').click()
  await toggle.click()
  await page.evaluate(() => window.release())
  assert.equal((await flush(second)).length, 1)
  assert.equal(await second.getByRole('switch').getAttribute('aria-checked'), 'false')
})
