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
async function open(t, { url = project, referer, signal, saved, previousDay, redirect = false,
  rejectFirst = false, onPost } = {}) {
  const site = new URL(url).origin
  const localStorage = []
  if (saved) localStorage.push({ name: preference, value: saved })
  if (previousDay) localStorage.push({ name: daily, value: JSON.stringify(previousDay) })
  const context = await browser.newContext({
    reducedMotion: 'reduce', serviceWorkers: 'block', viewport: { width: 320, height: 640 },
    storageState: { cookies: [], origins: [{ origin: site, localStorage }] },
  })
  t.after(() => context.close())
  const posts = []
  const unexpected = []
  const downloads = []
  await context.route('**/*', async route => {
    const req = route.request()
    const target = new URL(req.url())
    if (req.url() === endpoint && req.method() === 'POST') {
      posts.push({ headers: await req.allHeaders(), body: req.postData() })
      const headers = { 'access-control-allow-origin': site }
      if (onPost) return route.fulfill({ status: await onPost(posts.length), headers })
      if (rejectFirst && posts.length === 1) return route.fulfill({ status: 503, headers })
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
  await context.addInitScript(signal => {
    // Only this fully intercepted fixture models a regular browser. Real tests
    // use Playwright's actual automation signals and never post to the Worker.
    if (signal !== 'automation') Object.defineProperty(navigator, 'webdriver', { value: false })
    const agent = signal === 'crawler' ? 'Googlebot/2.1' :
      signal === 'headless' ? 'HeadlessChrome/140.0.0.0' : 'Chrome/140.0.0.0'
    Object.defineProperty(navigator, 'userAgent', { value:
      'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ' + agent + ' Safari/537.36' })
    if (signal === 'dnt') Object.defineProperty(navigator, 'doNotTrack', { value: '1' })
    if (signal === 'gpc') Object.defineProperty(navigator, 'globalPrivacyControl', { value: true })
    if (signal === 'no-locks') Object.defineProperty(navigator, 'locks', { value: undefined })
    if (signal === 'prerender' || signal === 'hidden') {
      let visible = false
      let prerender = signal === 'prerender'
      Object.defineProperties(document, {
        visibilityState: { get: () => visible ? 'visible' : 'hidden' },
        hidden: { get: () => !visible },
        prerendering: { get: () => prerender },
      })
      window.visibility = value => {
        visible = value
        document.dispatchEvent(new Event('visibilitychange'))
      }
      window.activate = () => {
        prerender = false
        document.dispatchEvent(new Event('prerenderingchange'))
      }
    }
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
  }, signal)
  const page = await context.newPage()
  // The visit now happens during navigation, before the first click.
  await page.clock.setFixedTime(new Date('2027-01-01T23:59:59Z'))
  await page.goto(url, { referer })
  if (url.endsWith('#exclude-me')) await page.waitForFunction(() => !location.hash)
  const state = () => page.evaluate(() => ({ ...localStorage }))
  const flush = async (tab = page) => {
    await tab.evaluate(async key => {
      // Queue behind any pending count, then await the intercepted request.
      await navigator.locks?.request(key, () => {})
      await Promise.all(window.pending)
    }, daily)
    return posts.map(post => JSON.parse(post.body))
  }
  return { context, page, posts, downloads, flush, state }
}

async function privacyButton(page) {
  const faq = page.locator('details').filter({ has: page.locator('#counts') })
  if (!await faq.evaluate(node => node.open)) await faq.locator('summary').click()
  return faq.locator('#counts button')
}

const visit = { event: 'visit', source: 'direct', platform: 'none', version, firstVisit: true, firstDownload: false }
const setup = { event: 'download', source: 'direct', platform: 'setup', version, firstVisit: false, firstDownload: true }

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

test('a passive visit counts immediately with no switch, identifier, raw referrer or URL', async t => {
  const { page, flush, posts, state } = await open(t, {
    url: project + '?utm_source=secret#downloads', referer: 'https://github.com/user/private?key=private',
  })
  assert.deepEqual(await flush(), [{ ...visit, source: 'github' }])
  assert.deepEqual(await state(), {
    [daily]: JSON.stringify({ day: '2027-01-01', platforms: [] }),
  })
  assert.equal(await page.locator('#downloads #counts, [role=switch]').count(), 0)
  const toggle = await privacyButton(page)
  assert.equal(await toggle.innerText(), 'Exclude this browser')
  const disclosure = await page.locator('#counts-info').textContent()
  assert.match(disclosure, /Cloudflare/i)
  assert.match(disclosure, /IP address/i)
  assert.match(disclosure, /400 days/i)
  assert.doesNotMatch(disclosure, /off by default|share anonymous counts|only after a click/i)
  for (const width of [1280, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 720 })
    assert.ok(await toggle.evaluate(element => {
      const button = element.getBoundingClientRect()
      return document.documentElement.scrollWidth <= innerWidth && button.width > 0 &&
        button.left >= 0 && button.right <= innerWidth
    }), 'Keep the exclusion button accessible at ' + width + 'px')
  }
  const policy = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content')
  assert.deepEqual(policy.match(/connect-src [^;]+/g), ['connect-src ' + endpoint])
  await page.reload()
  await page.goto(project + 'index.html', { referer: 'https://www.reddit.com/private' })
  assert.deepEqual(await flush(), [{ ...visit, source: 'github' }])
  assert.equal(posts[0].headers.referer, undefined)
  assert.equal(posts[0].headers.cookie, undefined)
})

test('an explicit index.html page also counts once before any interaction', async t => {
  const { flush } = await open(t, { url: project + 'index.html' })
  assert.deepEqual(await flush(), [visit])
})

for (const signal of ['hidden', 'prerender']) {
  test(signal + ' pages wait for a visible document and count only once', async t => {
    const { page, flush, state } = await open(t, { signal })
    assert.deepEqual(await flush(), [])
    assert.deepEqual(await state(), {})
    if (signal === 'prerender') {
      await page.evaluate(() => window.activate())
      assert.deepEqual(await flush(), [])
    }
    await page.evaluate(() => window.visibility(true))
    assert.deepEqual(await flush(), [visit])
    await page.evaluate(() => {
      window.visibility(false)
      window.visibility(true)
      window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))
    })
    assert.deepEqual(await flush(), [visit])
  })
}

test('returning to the same tab on a new UTC day counts once without a click', async t => {
  const { page, flush } = await open(t, { signal: 'hidden' })
  await page.evaluate(() => window.visibility(true))
  assert.deepEqual(await flush(), [visit])
  await page.evaluate(() => window.visibility(false))
  await page.clock.setFixedTime(new Date('2027-01-02T00:00:01Z'))
  await page.evaluate(() => window.visibility(true))
  assert.deepEqual(await flush(), [visit, visit])
})

test('scripted or cancelled downloads and local file checks never send a second event', async t => {
  const { page, flush, state } = await open(t)
  assert.deepEqual(await flush(), [visit])
  const before = await state()
  await page.locator('.demo').click()
  await page.locator('.download').evaluate(node => node.click())
  await page.locator('.download').evaluate(node => {
    node.addEventListener('click', event => event.preventDefault(), { once: true })
  })
  await page.locator('.download').click()
  const toggle = await privacyButton(page)
  await toggle.evaluate(node => node.click())
  const [picker] = await Promise.all([
    page.waitForEvent('filechooser'), page.getByRole('button', { name: 'Check my download' }).click(),
  ])
  await picker.setFiles({ name: 'personal.txt', mimeType: 'text/plain', buffer: Buffer.from('private') })
  await page.locator('#verify output[data-result="error"]').waitFor()
  assert.deepEqual(await state(), before)
  assert.deepEqual(await flush(), [visit])
})

test('count the first download once and each platform once per browser day across navigation', async t => {
  const { page, flush, state, posts, downloads } = await open(t, {
    url: project + '?utm_source=secret#downloads', referer: 'https://github.com/user/private?key=private',
  })
  assert.deepEqual(await flush(), [{ ...visit, source: 'github' }])
  await page.locator('.download svg').click()
  assert.deepEqual(await flush(), [{ ...visit, source: 'github' }, setup])
  // A return on the same day never records a second referral.
  await page.goto(project, { referer: 'https://www.reddit.com/private' })
  for (const link of await page.locator('.packages a').all()) await link.click()
  const platforms = ['setup', 'portable', 'mac', 'linux']
  const expected = [
    { ...visit, source: 'github' },
    ...platforms.map((platform, i) => ({ ...setup, platform, firstDownload: i === 0 })),
  ]
  assert.deepEqual(await flush(), expected)
  assert.equal(downloads.length, 5)
  assert.deepEqual(await state(), {
    [daily]: JSON.stringify({ day: '2027-01-01', platforms }),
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
      body: posts[i + 2].body,
    })
  }
  await page.clock.setFixedTime(new Date('2027-01-02T00:00:01Z'))
  await page.goto(project + '?utm_source=x', { referer: 'https://www.reddit.com/private' })
  expected.push({ ...visit, source: 'reddit' })
  assert.deepEqual(await flush(), expected)
  await page.locator('.download').press('Enter')
  assert.deepEqual(await flush(), [...expected, setup])
})

test('middle-click and left-click on the same download count once', async t => {
  const { page, flush } = await open(t)
  await page.locator('.download').click({ button: 'middle' })
  assert.deepEqual(await flush(), [visit, setup])
  await page.locator('.packages a').first().click()
  assert.deepEqual(await flush(), [visit, setup])
})

test('old records suppress duplicates and drop the saved source on the next download', async t => {
  const day = '2027-01-01'
  const { page, flush, state } = await open(t, {
    saved: 'on', previousDay: { day, source: 'github', platforms: ['mac'] },
  })
  assert.deepEqual(await flush(), [])
  await page.locator('.packages a[href$="macos-universal2.zip"]').click()
  assert.deepEqual(await flush(), [])
  await page.locator('.download').click()
  assert.deepEqual(await flush(), [{ ...setup, firstDownload: false }])
  assert.deepEqual(await state(), {
    [preference]: 'on',
    [daily]: JSON.stringify({ day, platforms: ['mac', 'setup'], source: 'direct' }),
  })
})

test('a previous opt-out still excludes page opens and downloads until explicitly reversed', async t => {
  const { page, flush, state } = await open(t, { saved: 'off' })
  await page.locator('.download').click()
  assert.deepEqual(await flush(), [])
  assert.deepEqual(await state(), { [preference]: 'off' })
  const toggle = await privacyButton(page)
  assert.equal(await toggle.innerText(), 'Allow counts again')
  await toggle.press('Space')
  assert.deepEqual(await flush(), [])
  await page.locator('.download').click()
  assert.deepEqual(await flush(), [{ ...setup, firstVisit: true }])
  await toggle.click()
  await page.getByRole('button', { name: 'Allow counts again' }).waitFor()
  assert.deepEqual(await state(), { [preference]: 'off' })
  await page.reload()
  await page.locator('.download').click()
  assert.deepEqual(await flush(), [{ ...setup, firstVisit: true }])
})

test('opening #exclude-me prevents the first visit and excludes later tabs', async t => {
  const { context, page, flush, state } = await open(t, { url: project + '#exclude-me' })
  assert.deepEqual(await state(), { [preference]: 'off' })
  assert.equal(page.url(), project)
  assert.ok(await page.locator('#counts-status').isVisible())
  assert.match(await page.locator('#counts-status').textContent(), /excluded/i)
  await page.locator('.download').click()
  assert.deepEqual(await flush(), [])
  const second = await context.newPage()
  await second.goto(project)
  await second.locator('.download').click()
  assert.deepEqual(await flush(second), [])
  await (await privacyButton(second)).click()
  await page.getByRole('button', { name: 'Exclude this browser' }).waitFor()
  assert.deepEqual(await flush(), [])
  await page.reload()
  assert.deepEqual(await flush(), [visit])
})

test('same-document #exclude-me clears the record and persists across reloads', async t => {
  const { page, flush, state } = await open(t)
  assert.deepEqual(await flush(), [visit])
  await page.goto(project + '#exclude-me')
  await page.waitForFunction(() => !location.hash)
  assert.deepEqual(await state(), { [preference]: 'off' })
  await page.reload()
  await page.locator('.download').click()
  assert.deepEqual(await flush(), [visit])
})

test('#exclude-me revokes a previous preference even when a privacy signal is active', async t => {
  const { page, flush, state } = await open(t, {
    url: project + '#exclude-me', saved: 'on', signal: 'gpc',
  })
  assert.deepEqual(await state(), { [preference]: 'off' })
  await page.locator('.download').click()
  assert.deepEqual(await flush(), [])
})

for (const [name, options] of [
  ['DNT', { signal: 'dnt' }], ['GPC', { signal: 'gpc' }], ['WebDriver', { signal: 'automation' }],
  ['Headless browser', { signal: 'headless' }], ['Crawler', { signal: 'crawler' }],
  ['another origin', { url: 'https://preview.invalid/BorrowSpace/' }],
  ['local preview', { url: 'http://localhost:4173/BorrowSpace/' }],
  ['another path', { url: project + 'other.html' }],
]) {
  test(name + ' blocks reporting and storage access, even with a previous opt-in', async t => {
    const { page, flush } = await open(t, { ...options, saved: 'on' })
    assert.ok(await page.locator('#counts').evaluate(element => element.hidden))
    await page.locator('.demo').click()
    await page.locator('.download').click()
    assert.deepEqual(await flush(), [])
    assert.equal(await page.evaluate(() => window.storageReads), 0)
  })
}

for (const signal of ['no-storage', 'read-only']) {
  test('downloads still work without reporting under ' + signal + ' conditions', async t => {
    const { page, flush, downloads } = await open(t, { signal, saved: 'on' })
    await page.locator('.download').click()
    assert.equal(downloads.length, 1)
    assert.deepEqual(await flush(), [])
    assert.ok(await (await privacyButton(page)).isDisabled())
  })
}

test('a rejected write waits for a real revisit instead of silently losing the day', async t => {
  const { page, flush, state } = await open(t, { rejectFirst: true })
  assert.deepEqual(await flush(), [visit])
  assert.deepEqual(await state(), {})
  await page.reload()
  assert.deepEqual(await flush(), [visit, visit])
  await page.reload()
  assert.deepEqual(await flush(), [visit, visit])
})

test('a delayed rejection serializes with a second tab and never blocks the download', async t => {
  let release
  const pending = new Promise(done => { release = done })
  const { page, context, posts, downloads, flush, state } = await open(t, {
    onPost: i => i === 1 ? pending : i === 2 ? 503 : 204,
  })
  const other = await context.newPage()
  await other.goto(project)
  await other.locator('.download').click()
  assert.equal(downloads.length, 1)
  assert.equal(posts.length, 1)
  release(503)
  assert.deepEqual(await flush(other), [visit, visit, { ...setup, firstVisit: true }])
  assert.deepEqual(await state(), {
    [daily]: JSON.stringify({ day: '2027-01-01', platforms: ['setup'] }),
  })
  await page.reload()
  assert.equal((await flush()).length, 3)
})

test('exclusion takes effect without waiting for a pending counter response', async t => {
  let release
  const pending = new Promise(done => { release = done })
  const { page, posts, flush, state } = await open(t, { onPost: () => pending })
  const toggle = await privacyButton(page)
  await toggle.click()
  await page.getByRole('button', { name: 'Allow counts again' }).waitFor()
  assert.equal(posts.length, 1)
  assert.deepEqual(await state(), { [preference]: 'off' })
  release(503)
  assert.deepEqual(await flush(), [visit])
  assert.deepEqual(await state(), { [preference]: 'off' })
})

test('website privacy in the footer opens the exclusion control without another count', async t => {
  const { page, flush } = await open(t)
  await page.getByRole('link', { name: 'Website privacy' }).click()
  await page.locator('#counts button').waitFor({ state: 'visible' })
  assert.deepEqual(await flush(), [visit])
})

test('without cross-tab locking, downloads work without recording or sending events', async t => {
  const { page, flush, state, downloads } = await open(t, { signal: 'no-locks' })
  await page.locator('.download').click()
  assert.equal(downloads.length, 1)
  assert.deepEqual(await state(), {})
  assert.deepEqual(await flush(), [])
})

test('count only exact official packages and never retry redirects', async t => {
  const { page, flush } = await open(t, { saved: 'on', redirect: true })
  const link = page.locator('.download')
  const real = await link.getAttribute('href')
  for (const url of [real + '?utm_source=secret', real + '#old', real.replace('setup.exe', 'other.exe'),
    real.replace('v' + version, 'v0.1.0')]) {
    await link.evaluate((node, next) => { node.href = next }, url)
    await link.click()
  }
  assert.deepEqual(await flush(), [visit])
  await link.evaluate((node, next) => { node.href = next }, real)
  await link.click()
  await link.click()
  assert.deepEqual(await flush(), [visit, setup])
})

test('two tabs count one visit and recheck an exclusion while waiting on a Web Lock', async t => {
  const { page, context, flush, state } = await open(t)
  const second = await context.newPage()
  await second.goto(project)
  await flush()
  assert.deepEqual(await flush(second), [visit])
  const toggle = await privacyButton(page)
  await page.evaluate(key => new Promise(ready => {
    navigator.locks.request(key, () => new Promise(release => { window.release = release; ready() }))
  }), daily)
  await second.locator('.download').click()
  await toggle.click()
  await page.getByRole('button', { name: 'Allow counts again' }).waitFor()
  await page.evaluate(() => window.release())
  assert.deepEqual(await flush(second), [visit])
  assert.deepEqual(await state(), { [preference]: 'off' })
  assert.equal(await (await privacyButton(second)).innerText(), 'Allow counts again')
})
