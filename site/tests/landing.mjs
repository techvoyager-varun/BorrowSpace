import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { after, before, test } from 'node:test'
import { chromium } from 'playwright-core'
import { preview } from 'vite'
import pkg from '../package.json' with { type: 'json' }
import { counterOrigin } from '../vite.config.js'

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

const project = 'https://github.com/techvoyager-varun/BorrowSpace'
const release = `${project}/releases/download/v${pkg.version}/`
const asset = `${release}BorrowSpace-${pkg.version}-`
const packages = [
  ['Windows Setup (x64) EXE', 'windows-x64-setup.exe'],
  ['Windows Portable (x64) ZIP', 'windows-x64.zip'],
  ['Mac Universal Apple silicon and Intel ZIP', 'macos-universal2.zip'],
  ['Ubuntu / Linux x64 TAR.GZ', 'linux-x64.tar.gz'],
]
const original = ['6 GB free', '12 GB free', '12 GB free']
const moved = ['30 GB free', '0 GB free', '0 GB free']
const staticTypes = ['document', 'font', 'image', 'script', 'stylesheet']

test('Download checker accepts only matching packages and sends no file data', async t => {
  const page = await browser.newPage({ reducedMotion: 'reduce', viewport: { width: 320, height: 640 } })
  t.after(() => page.close())
  const names = packages.map(([, suffix]) => 'BorrowSpace-' + pkg.version + '-' + suffix).sort()
  const hashes = names.map(name => createHash('sha256').update(name).digest('hex')).join(',')
  const base = server.resolvedUrls.local[0]
  const requested = []
  await page.route('**/*', async route => {
    const request = route.request()
    if (request.url() === base && request.method() === 'GET') {
      const response = await route.fetch()
      const body = (await response.text()).replace('BORROWSPACE_RELEASE_HASHES', hashes)
      return route.fulfill({ response, body })
    }
    // Chrome may revalidate the static favicon after the file picker closes.
    if (request.url() !== base + 'icon.svg' || request.method() !== 'GET') {
      requested.push(request.url())
    }
    if (!request.url().startsWith(base) || request.method() !== 'GET') return route.abort()
    return route.continue()
  })
  await page.goto(base + '#verify', { waitUntil: 'networkidle' })
  const pick = page.getByRole('button', { name: 'Check my download' })
  assert.ok((await page.locator('#verify-help').innerText()).includes(pkg.version))
  const output = page.locator('#verify output')
  const before = requested.length
  for (const [name, bytes, result] of [
    ...names.map(name => [name, name, 'match']),
    [names[0], names[1], 'error'],
    ['BorrowSpace-0.3.0-windows-x64.zip', names[3], 'error'],
    ['personal.txt', 'private', 'error'],
  ]) {
    const [picker] = await Promise.all([page.waitForEvent('filechooser'), pick.click()])
    await picker.setFiles({ name, mimeType: 'application/octet-stream', buffer: Buffer.from(bytes) })
    await page.locator('#verify output[data-result="' + result + '"]').waitFor()
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    const message = await output.textContent()
    if (result === 'match') assert.ok(message.includes(name))
    else if (name === names[0]) assert.match(message, /mismatch/)
    else assert.match(message, /original download/)
    assert.equal(await page.locator('#verify input').inputValue(), '')
  }
  assert.deepEqual(requested.slice(before), [])
  await checkStorage(page)
})

async function checkStorage(page) {
  assert.deepEqual(await page.context().storageState({ indexedDB: true }), { cookies: [], origins: [] })
  assert.equal(await page.evaluate(() => sessionStorage.length), 0)
  assert.deepEqual(await page.evaluate(() => caches.keys()), [])
}

test('Download checker stays hidden if a package link belongs to a different release', async t => {
  const page = await browser.newPage({ reducedMotion: 'reduce' })
  t.after(() => page.close())
  const base = server.resolvedUrls.local[0]
  const hashes = packages.map(([name]) => createHash('sha256').update(name).digest('hex')).join(',')
  await page.route(base, async route => {
    const response = await route.fetch()
    const body = (await response.text()).replace('BORROWSPACE_RELEASE_HASHES', hashes)
      .replace(asset + 'macos-universal2.zip', project + '/releases/download/v0.3.0/BorrowSpace-0.3.0-macos-universal2.zip')
    return route.fulfill({ response, body })
  })
  await page.goto(base)
  assert.ok(await page.getByRole('link', { name: /Watch the Open with demo/ }).isVisible())
  assert.ok(await page.locator('#verify').isHidden())
  await checkStorage(page)
})

test('The Open with walkthrough has an MP4 fallback without JavaScript', async t => {
  const page = await browser.newPage({ javaScriptEnabled: false, viewport: { width: 320, height: 640 } })
  t.after(() => page.close())
  await page.goto(server.resolvedUrls.local[0])
  for (const label of ['Watch the Open with demo (MP4)', 'Download the Open with demo (MP4)']) {
    const fallback = page.getByRole('link', { name: label })
    assert.equal(await fallback.getAttribute('href'), './open-with.mp4')
    assert.ok(await fallback.isVisible())
  }
  assert.ok(await page.locator('#open-with .watch').isHidden())
})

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
    const recording = base + 'demo.mp4'
    const virtualRecording = base + 'virtual-drive.mp4'
    const wifiRecording = base + 'wireless-drive.mp4'
    let watching = null
    // Refuse unexpected traffic before it leaves the browser. Also surface
    // CSP violations, which Chrome can block before a request is made.
    await page.route('**/*', route => {
      const request = route.request()
      const url = request.url()
      requests.push(url)
      const staticAsset = staticTypes.includes(request.resourceType()) || url === base + 'icon.svg'
        || (url === watching && request.resourceType() === 'media')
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
    assert.match(await page.title(), /^Borrow Space — /)
    assert.match(await page.locator('meta[property="og:title"]').getAttribute('content'), /^Borrow Space — /)
    assert.equal(await page.locator('meta[name="application-name"]').getAttribute('content'), 'Borrow Space')
    assert.equal(await page.getByRole('link', { name: 'Borrow Space on GitHub' }).getAttribute('href'), project)
    const brands = page.getByRole('link', { name: 'Borrow Space', exact: true })
    assert.equal(await brands.count(), 2)
    for (const brand of await brands.all()) {
      assert.ok(await brand.evaluate(el => {
        const logo = el.querySelector('img')
        return logo.naturalWidth > 0 && el.clientHeight <= logo.clientHeight + 1
      }), 'The logo and app name should fit on one line')
    }
    assert.ok(await page.locator('.masthead').evaluate(header => {
      const brand = header.querySelector('.brand').getBoundingClientRect()
      const nav = header.querySelector('nav').getBoundingClientRect()
      return nav.left - brand.right >= 8
    }), 'Leave space between the app name and the navigation')
    const policy = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content')
    const expected = counterOrigin ? counterOrigin + '/v1/count' : "'none'"
    assert.equal(policy.match(/connect-src [^;]+/g)?.join(' '), 'connect-src ' + expected)
    assert.equal(await page.locator('#downloads #counts, #downloads [role=switch]').count(), 0)
    assert.equal(await page.getByText('Share anonymous counts', { exact: true }).count(), 0)
    assert.ok(await page.locator('#counts').evaluate(element => element.hidden),
      'No counting control or reporting on the local preview')
    assert.match(policy, /media-src 'self'/)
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
    assert.equal(await download.getAttribute('href'), asset + 'windows-x64-setup.exe')
    const version = page.getByRole('link', { name: 'Release notes for version ' + pkg.version })
    assert.equal(await version.getAttribute('href'), project + '/releases/tag/v' + pkg.version)
    assert.equal((await version.innerText()).trim(), 'v' + pkg.version)
    assert.ok(await page.getByText('Unsigned x64 EXE', { exact: true }).isVisible())
    const preview = page.getByRole('link', { name: /Watch the Open with demo/ })
    assert.equal(await preview.getAttribute('href'), '#open-with-demo')
    assert.ok(await preview.isVisible())
    const overview = page.getByRole('region', { name: 'Where’s that file?' })
    const playOverview = overview.getByRole('button', { name: /Play walkthrough/ })
    assert.ok(await playOverview.locator('img').evaluate(image => image.complete && image.naturalWidth === 1600))
    assert.ok(await overview.getByText('Virtual drive overview', { exact: true }).isVisible())
    assert.ok(await overview.getByText(/shows when a file needs another access test/).isVisible())
    assert.equal(await page.getByText('What if Wi-Fi drops while I’m reading a PDF?').count(), 1)
    assert.ok(await overview.getByText('Virtual drive → Overview', { exact: true }).isVisible())
    const topics = await overview.locator('.tools a').evaluateAll(links => links.map(link => link.href))
    assert.deepEqual(topics, [
      'VIRTUAL-DRIVE.md', 'SHARING.md#connect-nearby', 'MOUNT.md', 'SHARING.md#keep-sharing',
      'WIRELESS-DRIVE.md#if-the-connection-drops', 'BALANCE.md#automatic-balance',
      'BALANCE.md#replace-a-device', 'APP-UPDATES.md',
    ].map(path => project + '/blob/main/docs/' + path))
    const offline = page.getByRole('region', { name: 'Take files with you' })
    const trigger = offline.getByRole('button', { name: /Play offline demo/ })
    assert.ok(await trigger.locator('img').evaluate(image => image.complete && image.naturalWidth === 1600))
    assert.ok(await offline.getByText('Before you travel').isVisible())
    for (const step of ['Virtual drive → Files → Check access', 'Local only', 'Prepare offline', 'Test offline']) {
      assert.ok(await offline.getByText(step, { exact: true }).isVisible())
    }
    const guides = await offline.getByRole('link').evaluateAll(links => links.map(link => link.href))
    assert.deepEqual(guides, [
      'STORAGE-TOOLS.md#prepare-for-a-trip', 'TRANSFERS.md', 'FOLDERS.md', 'TRUSTED.md',
      'STORAGE-TOOLS.md#return-space', 'STORAGE-TOOLS.md#keep-an-extra-copy',
      'STORAGE-TOOLS.md#recover-intact-files', 'STORAGE-TOOLS.md#swap-two-files', 'UPDATES.md',
    ].map(path => project + '/blob/main/docs/' + path))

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
    await page.getByRole('link', { name: 'Open it in your usual app' }).click()
    await page.waitForURL('**/BorrowSpace/#open-with')
    const viewers = page.getByRole('region', { name: 'Open with your apps' })
    assert.ok(await viewers.getByText('Built-in mounts · ' + pkg.version).isVisible())
    assert.match(await viewers.innerText(), /Borrow Space is the only download.*supported Windows, macOS and Ubuntu desktops.*system features enabled/)
    assert.match(await viewers.locator('figcaption').innerText(), /0\.7\.0 walkthrough/)
    const playOpenWith = viewers.getByRole('button', { name: /Play Open with demo/ })
    assert.ok(await playOpenWith.locator('img').evaluate(image => image.complete &&
      image.naturalWidth === 1600 && image.naturalHeight === 900))
    assert.deepEqual(await viewers.getByRole('link').evaluateAll(links => links.map(a => a.getAttribute('href'))), [
      '#virtual-drive', '#wireless', project + '/blob/main/docs/USING-FILES.md#open-with',
    ])
    for (const label of ['Open with…', 'Tools → Folders', '7-Zip File Manager', 'PDF reader', 'VLC', 'mpv']) {
      assert.ok(await viewers.getByText(label).first().isVisible(), label)
    }
    const examples = viewers.locator('dd')
    assert.doesNotMatch(await page.content(), /\bwin[-\s]*fsp\b/i, 'Keep Windows driver references generic in copy and links')
    assert.match(await examples.filter({ hasText: '7-Zip' }).innerText(), /Windows 10 and 11.*built-in support.*read-only/)
    assert.match(await examples.filter({ hasText: 'PDF reader' }).innerText(), /browser marked Direct stream/)
    assert.match(await examples.filter({ hasText: 'VLC' }).innerText(), /mpv marked Direct stream/)
    for (const topic of await viewers.locator('details').all()) {
      await topic.locator('summary').click()
      assert.ok(await topic.locator('p').first().isVisible())
    }
    const requirements = viewers.getByRole('link', { name: 'desktop app requirements' })
    assert.equal(await requirements.getAttribute('href'), project + '/blob/main/docs/USING-FILES.md#desktop-app-requirements')
    const windowsHelp = await viewers.locator('details').filter({ hasText: 'Windows Cloud Files' }).innerText()
    for (const text of ['Windows 10 and 11', 'built-in Windows Cloud Files', 'temporary read-only file',
      'local NTFS drive outside synced folders', 'cache part or all of the file as unencrypted data',
      'Edge', 'Chrome', 'Firefox', 'Brave', 'Safari', 'Direct stream', 'works only on this computer']) {
      assert.ok(windowsHelp.includes(text), text)
    }
    assert.match(windowsHelp, /no cloud account or upload/i)
    const folders = await viewers.locator('details').filter({ hasText: 'How does Open as folder work?' }).innerText()
    for (const label of ['Virtual drive → Files', 'In Wireless, choose Read first', 'macOS uses built-in WebDAV',
      'WebClient service if Cloud Files is unavailable', 'Ubuntu Desktop', 'FUSE 3', 'already installed',
      'local users and apps', 'system mount information', 'full, readable copy on disk']) {
      assert.ok(folders.includes(label), label)
    }
    const copyOptions = await viewers.locator('details').filter({ hasText: 'Save and open…' }).innerText()
    assert.match(copyOptions, /one full copy plus 64 MiB/)
    assert.match(copyOptions, /unencrypted copy only after you choose the folder/)
    assert.match(copyOptions, /missing or disabled, try Direct stream/)
    for (const label of ['Windows Cloud Files', 'FUSE 3', 'Save a full copy in a folder I choose',
      'Save a copy', 'Choose another app…',
      'Always use this app', 'Unmount', 'Close link', 'Close file']) {
      assert.ok(await viewers.getByText(label, { exact: true }).isVisible(), label)
    }
    await checkWidth()

    const splitLink = mobile
      ? page.getByRole('link', { name: 'one file across several computers' })
      : page.getByRole('navigation').getByRole('link', { name: 'Virtual drive' })
    await splitLink.click()
    await page.waitForURL('**/BorrowSpace/#virtual-drive')
    const virtual = page.getByRole('region', { name: 'Virtual drive' })
    const virtualGuide = project + '/blob/main/docs/VIRTUAL-DRIVE.md'
    assert.equal(await virtual.getByRole('link', { name: 'Setup guide' }).getAttribute('href'), project + '/blob/main/docs/WIRELESS-DRIVE.md')
    await virtual.getByRole('link', { name: 'Before or after starting a download?' }).click()
    await page.waitForURL('**/BorrowSpace/#file-downloads')
    const transfers = virtual.getByRole('region', { name: 'When to use Borrow Space' })
    for (const label of ['Files → Transfers → Download', 'Save as', 'Mount drive', 'Unmount', 'other closed files',
      'Files → Add files', 'Verify', 'Open as folder']) {
      assert.ok(await transfers.getByText(label, { exact: true }).isVisible(), label)
    }
    assert.ok(await transfers.getByRole('link', { name: 'Open with…' }).isVisible())
    assert.match(await transfers.innerText(), /can’t take over another app’s partial file/)
    assert.match(await transfers.innerText(), /mount limits.*Mount drive.*Save as/)
    assert.match(await transfers.innerText(), /Windows WebClient limits reads.*50 MB by default.*Transfers → Download.*Open with….*Open as folder.*Windows Cloud Files/)
    assert.deepEqual(await transfers.getByRole('link').evaluateAll(links => links.map(a => a.getAttribute('href'))), [
      project + '/blob/main/docs/TRANSFERS.md#which-links-work', virtualGuide + '#writable-mounts', '#how', '#open-with',
    ])
    await virtual.getByRole('link', { name: 'Using three or more computers?' }).click()
    await page.waitForURL('**/BorrowSpace/#more-computers')
    const hosts = virtual.getByRole('region', { name: 'Three computers, one file' })
    assert.deepEqual(await hosts.locator('figure strong').allTextContents(), ['8 GB', '8 GB', '8 GB'])
    assert.ok(await hosts.getByText('Storage → Add computer', { exact: true }).isVisible())
    assert.ok(await hosts.getByText('Storage → Add folder', { exact: true }).isVisible())
    assert.deepEqual(await virtual.locator('.split-values strong').allTextContents(), ['5 GB', '15 GB'])
    const limits = virtual.locator('.split-values small')
    assert.deepEqual(await limits.allTextContents(), ['5 GB limit', '16 GB limit'])
    assert.ok(await virtual.getByText('Add computer', { exact: true }).isVisible())
    const size = virtual.getByRole('spinbutton', { name: 'File size in GB' })
    const share = virtual.getByRole('slider')
    for (const [key, laptop] of [['Home', 1], ['ArrowRight', 2], ['End', 19], ['ArrowLeft', 18]]) {
      await share.press(key)
      assert.deepEqual(await virtual.locator('.split-values strong').allTextContents(), [laptop + ' GB', (20 - laptop) + ' GB'])
      assert.ok((await share.getAttribute('aria-valuetext')).startsWith(laptop + ' GB on the laptop and ' + (20 - laptop) + ' GB on the Wi-Fi computer.'))
    }
    assert.deepEqual(await limits.allTextContents(), ['19 GB limit', '2 GB limit'])
    for (const topic of await virtual.locator('details').all()) {
      await topic.locator('summary').click()
      assert.ok(await topic.locator('p').first().isVisible())
    }
    const tip = virtual.locator('#split-tip')
    assert.match(await tip.textContent(), /Wi-Fi computer limit to 2 GB/)
    await share.fill('10')
    assert.deepEqual(await limits.allTextContents(), ['11 GB limit', '11 GB limit'])
    await share.fill('5')
    assert.match(await tip.textContent(), /laptop limit to 5 GB/)
    await virtual.getByRole('radio', { name: 'USB drive' }).check()
    assert.match(await tip.textContent(), /USB drive limit to 16 GB/)
    assert.ok(!await virtual.getByText('Add computer', { exact: true }).isVisible())
    assert.ok(await virtual.locator('#usb-step').isVisible())
    await size.fill('36')
    assert.deepEqual(await virtual.locator('.split-values strong').allTextContents(), ['5 GB', '31 GB'])
    assert.deepEqual(await limits.allTextContents(), ['5 GB limit', '32 GB limit'])
    assert.equal(await virtual.locator('#usb-cap').textContent(), '32 GB')
    await size.fill('2')
    assert.ok(await share.isDisabled())
    assert.deepEqual(await limits.allTextContents(), ['2 GB limit', '2 GB limit'])
    for (const invalid of ['', '0', '1', '5.5', '100001']) {
      await size.fill(invalid)
      assert.equal(await size.getAttribute('aria-invalid'), 'true')
      assert.ok(await virtual.getByRole('alert').isVisible())
      assert.ok(await share.isDisabled())
      assert.ok(!(await virtual.innerText()).includes('NaN'))
    }
    await size.fill('100000')
    assert.deepEqual(await limits.allTextContents(), ['5 GB limit', '99,998 GB limit'])
    await checkWidth()
    await size.fill('20')
    await virtual.getByRole('radio', { name: 'Wi-Fi computer' }).check()
    assert.deepEqual(await limits.allTextContents(), ['5 GB limit', '16 GB limit'])
    assert.ok(await share.isEnabled())
    assert.ok(!await virtual.locator('#usb-step').isVisible())
    assert.equal(await virtual.locator('#host-cap').textContent(), '16 GB')
    assert.equal(await virtual.locator('#wifi-cap').textContent(), '16 GB')
    assert.equal(await virtual.getByRole('link', { name: 'Virtual drive guide' }).getAttribute('href'), virtualGuide)
    assert.equal(await virtual.getByRole('link', { name: 'Open with…' }).getAttribute('href'), '#open-with')
    for (const label of ['Add folder', 'Files → Download', 'Open in browser', 'Storage → Change limit', 'Recovery → Back up library', 'Mount drive']) {
      assert.ok(await virtual.getByText(label, { exact: true }).first().isVisible())
    }
    assert.equal(await virtual.getByRole('link', { name: 'Check mount support and limits' }).getAttribute('href'), virtualGuide + '#writable-mounts')
    assert.match(await virtual.innerText(), /Windows WebClient, built-in WebDAV on macOS or system FUSE 3 on Ubuntu Desktop/)
    assert.match(await virtual.innerText(), /Other local users or apps.*mount URL.*cache entire files in readable form on disk/)
    await checkWidth()
    await page.getByRole('navigation').getByRole('link', { name: 'Wireless' }).click()
    await page.waitForURL('**/BorrowSpace/#wireless')
    const wireless = page.getByRole('region', { name: 'Wireless' })
    const wirelessGuide = wireless.getByRole('link', { name: 'Wireless guide' })
    assert.equal(await wirelessGuide.getAttribute('href'), project + '/blob/main/docs/WIRELESS.md')
    for (const label of ['Share space', 'Connect', 'Store files', 'Back up keys', 'Free space']) {
      assert.ok(await wireless.getByText(label, { exact: true }).isVisible())
    }
    for (const topic of await wireless.locator('details').all()) {
      await topic.locator('summary').click()
      assert.ok(await topic.locator('p').first().isVisible())
    }
    for (const label of ['Read', 'Open in browser', 'Open as folder', 'Bring back', 'Import keys', 'Make visible', 'Find nearby', 'Keep sharing']) {
      assert.ok(await wireless.getByText(label, { exact: true }).isVisible())
    }
    assert.equal(await wireless.getByRole('link', { name: 'Open with…' }).getAttribute('href'), '#open-with')
    assert.match(await wireless.innerText(), /Open as folder.*one read-only file in your file manager/)
    await checkWidth()

    await page.getByRole('link', { name: 'All downloads' }).click()
    await page.waitForURL('**/BorrowSpace/#downloads')
    const downloads = page.getByRole('region', { name: 'Downloads' })
    const warning = downloads.locator('#upgrade')
    assert.ok(await warning.isVisible())
    assert.ok((await warning.innerText()).includes('Upgrading to ' + pkg.version))
    assert.match(await warning.textContent(), /mounted drive upgrades the library to format 4/)
    assert.match(await warning.textContent(), /0\.5\.0 and earlier cannot reopen it/)
    assert.ok(await warning.evaluate(el => el.getBoundingClientRect().bottom <=
      document.querySelector('.packages').getBoundingClientRect().top))
    assert.equal(await downloads.locator('.packages a').count(), packages.length)
    for (const [name, file] of packages) {
      const link = downloads.getByRole('link', { name, exact: true })
      assert.equal(await link.getAttribute('href'), asset + file)
      assert.ok(await link.isVisible())
    }
    const guide = downloads.getByRole('link', { name: 'Installation guide' })
    assert.equal(await guide.getAttribute('href'), project + '/blob/main/docs/INSTALL.md')
    const checksums = downloads.getByRole('link', { name: 'SHA256SUMS.txt' })
    assert.equal(await checksums.getAttribute('href'), release + 'SHA256SUMS.txt')
    const signature = downloads.getByRole('link', { name: 'Ed25519 signature' })
    assert.equal(await signature.getAttribute('href'), release + 'SHA256SUMS.txt.sig')
    await checkWidth()

    const access = page.getByRole('region', { name: 'Need a file?' })
    const fileGuide = project + '/blob/main/docs/USING-FILES.md'
    assert.equal(await access.getByRole('link', { name: 'File access guide' }).getAttribute('href'), fileGuide)
    assert.ok(await access.getByText('Save a copy', { exact: true }).isVisible())
    assert.ok(await access.getByText('School/Poster.pdf', { exact: true }).first().isVisible())
    for (const step of await access.locator('details').all()) {
      if (!await step.evaluate(details => details.open)) await step.locator('summary').click()
      assert.ok(await step.locator('p').first().isVisible())
    }
    assert.ok(await access.getByText('00001/Poster.pdf', { exact: true }).isVisible())
    assert.ok(await access.getByText('00000/Trip.mp4', { exact: true }).isVisible())
    const playback = access.getByRole('link', { name: 'movie playback guide' })
    assert.equal(await playback.getAttribute('href'), fileGuide + '#watch-a-movie')
    await checkWidth()

    await page.getByRole('link', { name: 'FAQ' }).click()
    await page.waitForURL('**/BorrowSpace/#faq')
    const questions = page.locator('#faq details')
    assert.ok(await questions.count() > 0)
    for (const question of await questions.all()) {
      await question.locator('summary').click()
      assert.ok(await question.locator('p').first().isVisible())
    }
    const setupGuide = page.getByRole('link', { name: 'Windows setup guide' })
    assert.equal(await setupGuide.getAttribute('href'), project + '/blob/main/docs/INSTALL.md#windows')
    assert.ok(await page.getByText('Borrow Space.exe', { exact: true }).isVisible())
    assert.ok(await page.getByText('Guide → Add to Applications', { exact: true }).isVisible())
    assert.equal(await page.getByText('BorrowSpace.exe', { exact: true }).count(), 0)
    await checkWidth()
    // Chrome can revalidate the favicon on hash navigation with routing enabled.
    assert.deepEqual(requests.slice(initialRequests).filter(url => url !== base + 'icon.svg'), [])
    const dialog = page.getByRole('dialog', { name: 'Desktop demo' })
    const video = page.locator('#demo video')
    assert.equal(await video.getAttribute('src'), null)
    assert.ok(!requests.includes(recording), 'The MP4 must wait for an explicit open')

    watching = recording
    if (mobile) {
      // Simulate an incoming README link, with playback left to the viewer.
      await page.emulateMedia({ reducedMotion: 'reduce' })
      await page.goto('about:blank')
      await page.goto(base + '#demo')
    } else {
      await page.getByRole('button', { name: 'Watch demo' }).click()
    }
    await dialog.waitFor()
    assert.equal(await dialog.getByRole('link', { name: 'Download MP4' }).getAttribute('href'), './demo.mp4')
    await page.waitForFunction(() => {
      const video = document.querySelector('#demo video')
      const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
      return video.error || (video.videoWidth > 0 && (reduced || video.currentTime > 0))
    })
    assert.ok(requests.includes(recording))
    assert.ok(await video.evaluate(v => v.controls && !v.error))
    assert.equal(await video.evaluate(v => v.paused), mobile)
    await checkWidth()
    assert.ok(await dialog.evaluate(node => {
      const box = node.getBoundingClientRect()
      return node.scrollWidth <= node.clientWidth && node.scrollHeight <= node.clientHeight
        && box.left >= 0 && box.top >= 0 && box.right <= innerWidth && box.bottom <= innerHeight
    }))
    if (mobile) await dialog.getByRole('button', { name: 'Close demo' }).click()
    else await page.keyboard.press('Escape')
    await dialog.waitFor({ state: 'hidden' })
    await page.waitForFunction(() => !document.querySelector('#demo video').hasAttribute('src'))
    assert.ok(await video.evaluate(v => v.paused))
    assert.notEqual(new URL(page.url()).hash, '#demo')

    const driveDialog = page.locator('#virtual-drive-demo')
    const driveVideo = driveDialog.locator('video')
    assert.equal(await driveVideo.getAttribute('src'), null)
    assert.ok(!requests.includes(virtualRecording), 'Opening the original demo must not request the second video')
    watching = virtualRecording
    if (mobile) {
      await page.goto(base + '#virtual-drive-demo')
    } else {
      await virtual.getByRole('button', { name: /USB walkthrough/ }).click()
    }
    await driveDialog.waitFor()
    assert.equal(await driveDialog.getByRole('link', { name: 'Download MP4' }).getAttribute('href'), './virtual-drive.mp4')
    await page.waitForFunction(() => {
      const video = document.querySelector('#virtual-drive-demo video')
      const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
      return video.error || (video.videoWidth > 0 && (reduced || video.currentTime > 0))
    })
    assert.ok(requests.includes(virtualRecording))
    assert.ok(await driveVideo.evaluate(v => v.controls && !v.error && v.videoWidth === 1600 && v.videoHeight === 900))
    assert.equal(await driveVideo.evaluate(v => v.paused), mobile)
    assert.ok(await driveDialog.evaluate(node => {
      const box = node.getBoundingClientRect()
      return node.scrollWidth <= node.clientWidth && node.scrollHeight <= node.clientHeight
        && box.left >= 0 && box.top >= 0 && box.right <= innerWidth && box.bottom <= innerHeight
    }))
    await driveDialog.getByRole('button', { name: 'Close walkthrough' }).click()
    await driveDialog.waitFor({ state: 'hidden' })
    await page.waitForFunction(() => !document.querySelector('#virtual-drive-demo video').hasAttribute('src'))
    assert.ok(await driveVideo.evaluate(v => v.paused))
    assert.notEqual(new URL(page.url()).hash, '#virtual-drive-demo')
    const wifi = page.locator('#wireless-drive-demo')
    const wifiVideo = wifi.locator('video')
    assert.equal(await wifiVideo.getAttribute('src'), null)
    assert.ok(!requests.includes(wifiRecording), 'Older demos must not preload the Wi-Fi video')
    watching = wifiRecording
    if (mobile) {
      await page.goto('about:blank')
      await page.goto(base + '#wireless-drive-demo')
    } else {
      await virtual.getByRole('button', { name: /Wi-Fi walkthrough/ }).click()
    }
    await wifi.waitFor()
    assert.equal(await wifi.getByRole('link', { name: 'Download MP4' }).getAttribute('href'), './wireless-drive.mp4')
    await page.waitForFunction(() => {
      const video = document.querySelector('#wireless-drive-demo video')
      const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
      return video.error || (video.videoWidth > 0 && (reduced || video.currentTime > 0))
    })
    assert.ok(requests.includes(wifiRecording))
    assert.ok(await wifiVideo.evaluate(v => v.controls && !v.error && v.videoWidth === 1600 &&
      v.videoHeight === 900 && Math.abs(v.duration - 37.2) < 0.05))
    assert.equal(await wifiVideo.evaluate(v => v.paused), mobile)
    assert.ok(await wifi.evaluate(node => {
      const box = node.getBoundingClientRect()
      return node.scrollWidth <= node.clientWidth && node.scrollHeight <= node.clientHeight
        && box.left >= 0 && box.top >= 0 && box.right <= innerWidth && box.bottom <= innerHeight
    }))
    await wifi.getByRole('button', { name: 'Close Wi-Fi walkthrough' }).click()
    await wifi.waitFor({ state: 'hidden' })
    await page.waitForFunction(() => !document.querySelector('#wireless-drive-demo video').hasAttribute('src'))
    assert.notEqual(new URL(page.url()).hash, '#wireless-drive-demo')

    // Poster previews, incoming video links and the hero link share one player.
    for (const [name, opener, close, seconds, tolerance] of [
      ['offline', trigger, 'Close offline demo', 59.1, 0.05],
      ['overview', playOverview, 'Close overview', 38.5, 0.1],
      ['open-with', preview, 'Close Open with demo', 24, 0.05],
    ]) {
      const hash = '#' + name + '-demo'
      const player = page.locator(hash)
      const clip = player.locator('video')
      assert.equal(await clip.getAttribute('src'), null)
      if (name === 'open-with') {
        assert.equal(await playOpenWith.locator('small').textContent(), '0:' + seconds)
        assert.equal(await preview.locator('span').textContent(), seconds + 's')
      }
      watching = base + name + '.mp4'
      assert.ok(!requests.includes(watching), 'Never preload ' + name + '.mp4')
      if (mobile) {
        await page.goto('about:blank')
        await page.goto(base + hash)
      } else {
        await opener.click()
      }
      await player.waitFor()
      const download = player.getByRole('link', { name: 'Download MP4' })
      assert.equal(await download.getAttribute('href'), './' + name + '.mp4')
      assert.equal(await clip.getAttribute('poster'), './' + name + '.webp')
      await page.waitForFunction(selector => {
        const video = document.querySelector(selector)
        const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
        return video.error || (video.videoWidth > 0 && (reduced || video.currentTime > 0))
      }, hash + ' video')
      assert.ok(requests.includes(watching))
      assert.ok(await clip.evaluate(v => v.controls && !v.error && v.videoWidth === 1600 && v.videoHeight === 900))
      assert.ok(Math.abs(await clip.evaluate(v => v.duration) - seconds) < tolerance, name + ' duration')
      assert.equal(await clip.evaluate(v => v.paused), mobile)
      assert.ok(await player.evaluate(node => {
        const box = node.getBoundingClientRect()
        return node.scrollWidth <= node.clientWidth && node.scrollHeight <= node.clientHeight
          && box.left >= 0 && box.top >= 0 && box.right <= innerWidth && box.bottom <= innerHeight
      }))
      if (name === 'open-with') {
        const description = await clip.getAttribute('aria-describedby')
        const steps = await player.locator('#' + description).textContent()
        for (const word of ['PDF', 'Unmount', 'VLC', 'Direct stream', 'Close link']) assert.ok(steps.includes(word))
      }
      await player.getByRole('button', { name: close }).click()
      await player.waitFor({ state: 'hidden' })
      await page.waitForFunction(selector => !document.querySelector(selector).hasAttribute('src'), hash + ' video')
      assert.ok(await clip.evaluate(v => v.paused))
      assert.notEqual(new URL(page.url()).hash, hash)
      if (name === 'offline') continue
      const poster = name === 'open-with' ? playOpenWith : playOverview
      await poster.press('Enter')
      await player.waitFor()
      // A visible dialog can precede its first media request. Wait for that
      // request before Escape and for cleanup before allowing the next clip.
      await page.waitForFunction(selector => document.querySelector(selector).videoWidth > 0, hash + ' video')
      await page.keyboard.press('Escape')
      await player.waitFor({ state: 'hidden' })
      await page.waitForFunction(selector => !document.querySelector(selector).hasAttribute('src'), hash + ' video')
      assert.ok(await poster.evaluate(button => document.activeElement === button))
    }
    await checkStorage(page)
    assert.deepEqual(errors, [])
  })
}
